"""
Acesso aos arquivos do ESP pelo raw REPL do MicroPython, sem ampy.

A porta é aberta com DTR e RTS desligados e nunca mexe nessas linhas: abrir a porta com elas ligadas (padrão do
pyserial e do ampy) ou pulsar o RTS deixou o conversor USB-serial do TR mudo várias vezes, só voltando ao tirar o USB e
a fonte. Toda leitura tem prazo, então um ESP que não responde vira erro em vez de travar a GUI.
"""
import binascii
import hashlib
import time

import serial

_RAW_PROMPT = b'raw REPL; CTRL-B to exit\r\n>'
_CHUNK = 256


class EspError(Exception):
    pass


class EspFiles:
    """
    Uso:
        with EspFiles('COM5') as esp:
            esp.put('config/session_config.json', data)

    Ao sair, faz soft reset (Ctrl-D) para o main.py voltar a rodar.
    """

    def __init__(self, port, baudrate=115200, timeout=10):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.ser = None
        self._buffer = b''

    def __enter__(self):
        self.ser = serial.Serial()
        self.ser.port = self.port
        self.ser.baudrate = self.baudrate
        self.ser.timeout = 0.1
        self.ser.dtr = False
        self.ser.rts = False

        try:
            self.ser.open()
        except serial.SerialException as e:
            raise EspError(f'Não foi possível abrir a porta {self.port}: {e}')

        try:
            self._enter_raw_repl()
        except Exception:
            self.ser.close()
            raise

        return self

    def __exit__(self, *exc):
        try:
            self.ser.write(b'\x02')  # sai do raw REPL
            time.sleep(0.1)
            self.ser.write(b'\x04')  # soft reset: roda boot.py e main.py de novo
            self.ser.flush()
            time.sleep(0.1)
        except serial.SerialException:
            pass
        finally:
            self.ser.close()

    def _read_until(self, ending, timeout=None):
        """Devolve tudo até `ending` (inclusive); o que chegou depois fica guardado para a próxima leitura."""
        deadline = time.monotonic() + (timeout or self.timeout)

        while ending not in self._buffer:
            if time.monotonic() >= deadline:
                raise EspError('O ESP não respondeu a tempo. Verifique o cabo e a alimentação.')

            self._buffer += self.ser.read(self.ser.in_waiting or 1)

        end = self._buffer.index(ending) + len(ending)
        data, self._buffer = self._buffer[:end], self._buffer[end:]

        return data

    def _enter_raw_repl(self):
        # Ctrl-C interrompe o loop do main.py; se o ESP ainda estiver no boot, as tentativas seguintes pegam o REPL
        for _ in range(3):
            self.ser.write(b'\r\x03\x03')
            time.sleep(0.2)
            self.ser.reset_input_buffer()
            self._buffer = b''
            self.ser.write(b'\x01')

            try:
                self._read_until(_RAW_PROMPT, timeout=3)

                return
            except EspError:
                time.sleep(1)

        raise EspError('Não foi possível acessar o ESP (raw REPL). Verifique o cabo e a alimentação.')

    def exec(self, code, timeout=None):
        """Executa o código no ESP e devolve o que ele imprimiu. Erro no ESP vira EspError."""
        data = code.encode('utf-8')

        for i in range(0, len(data), _CHUNK):
            self.ser.write(data[i:i + _CHUNK])
            time.sleep(0.01)

        self.ser.write(b'\x04')

        self._read_until(b'OK', timeout)
        out = self._read_until(b'\x04', timeout)[:-1]
        err = self._read_until(b'\x04', timeout)[:-1]
        self._read_until(b'>', timeout)

        if err:
            raise EspError(err.decode('utf-8', 'replace').strip().splitlines()[-1])

        return out.decode('utf-8', 'replace')

    def listdir(self, path='/'):
        return eval(self.exec(f"import os\nprint(os.listdir({path!r}))"))

    def get(self, remote):
        out = self.exec(
            "import ubinascii\n"
            f"with open({remote!r}, 'rb') as f:\n"
            "    while True:\n"
            f"        b = f.read({_CHUNK})\n"
            "        if not b:\n"
            "            break\n"
            "        print(ubinascii.hexlify(b).decode())\n"
        )

        return binascii.unhexlify(''.join(out.split()))

    def put(self, remote, data):
        """Grava o arquivo em um temporário, confere o hash e só então substitui o original."""
        tmp = remote + '.tmp'
        self.exec(f"f = open({tmp!r}, 'wb')")

        for i in range(0, len(data), _CHUNK):
            self.exec(f"f.write({data[i:i + _CHUNK]!r})")

        remote_hash = self.exec(
            "f.close()\n"
            "import uhashlib, ubinascii\n"
            f"print(ubinascii.hexlify(uhashlib.sha256(open({tmp!r}, 'rb').read()).digest()).decode())"
        ).strip()

        if remote_hash != hashlib.sha256(data).hexdigest():
            self.exec(f"import os\nos.remove({tmp!r})")
            raise EspError(f'O arquivo {remote} chegou corrompido no ESP.')

        self.exec(
            "import os\n"
            "try:\n"
            f"    os.remove({remote!r})\n"
            "except OSError:\n"
            "    pass\n"
            f"os.rename({tmp!r}, {remote!r})"
        )

    def remove(self, remote):
        self.exec(f"import os\nos.remove({remote!r})")
