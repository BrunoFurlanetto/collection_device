import json
import time
import serial


class ESPSerialClient:
    """
    Client for sending commands to ESP32 over serial and waiting for responses.
    """
    def __init__(self, config_path='src/config/session_config.json', baud=115200):
        """
        :param config_path: Path to the JSON file with 'PORT' key.
        :param baud: Baud rate for the serial connection.
        """
        self.baud = baud
        self.port = self._load_port(config_path)
        self.ser = None

    @staticmethod
    def _load_port(config_path):
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
            return cfg['PORT']
        except Exception as e:
            raise RuntimeError(f"Failed to load port from {config_path}: {e}")

    def open(self):
        """Open the serial connection."""
        if self.ser and self.ser.is_open:

            return
        try:
            self.ser = serial.Serial(port=self.port, baudrate=self.baud, timeout=1)
            time.sleep(2)
            self.ser.reset_input_buffer()
            self.ser.reset_output_buffer()
        except serial.SerialException as e:
            raise RuntimeError(f"Unable to open serial port {self.port}: {e}")

    def close(self):
        """Close the serial connection."""
        if self.ser and self.ser.is_open:
            self.ser.close()

    def send_command_and_wait(self, command, on_message=None, success_resp='SUCCESS', timeout=300,
                              retry_on_unknown=True, max_retries=5, read_interval=0.1):
        """
        Send a command to the ESP and wait for a specific success response.

        Runs in a worker thread, so it never touches Tkinter: every message goes to `on_message`, which must hand it
        over to the main thread.

        :param command: Command string (no newline appended).
        :param on_message: Callable receiving each line sent by the ESP (and the failure reason, if any).
        :param success_resp: The response indicating success.
        :param timeout: Max time in seconds to wait for the success response.
        :param retry_on_unknown: If True, retry command when receiving UNKNOWN_COMMAND.
        :param max_retries: Max number of retries on unknown command.
        :param read_interval: Delay before resending a command.
        :return: (successful, list_of_responses)
        """
        notify = on_message or (lambda message: None)
        responses = []
        retries = 0
        cmd = command.strip()
        pending = b''

        try:
            if not self.ser or not self.ser.is_open:
                self.open()

            # Descarta sobras de comandos anteriores para não confundir a resposta deste
            self.ser.reset_input_buffer()
            self.ser.write(cmd.encode('utf-8'))
            self.ser.flush()
            deadline = time.monotonic() + timeout

            while time.monotonic() < deadline:
                chunk = self.ser.readline()

                if not chunk:
                    continue

                # O readline devolve uma linha pela metade quando o timeout da porta cai no meio dela
                pending += chunk

                if not pending.endswith(b'\n'):
                    continue

                line = pending.decode('utf-8', errors='ignore').strip()
                pending = b''

                if not line:
                    continue

                if retry_on_unknown and line == 'ERROR:UNKNOWN_COMMAND':
                    retries += 1

                    if retries > max_retries:
                        notify('O ESP não reconheceu o comando.')

                        return False, responses

                    time.sleep(read_interval)
                    self.ser.write(cmd.encode('utf-8'))
                    self.ser.flush()

                    continue

                responses.append(line)

                if line == success_resp:
                    return True, responses

                if line.startswith('ERROR:'):
                    notify(f'Erro no ESP: {line[len("ERROR:"):]}')

                    return False, responses

                notify(line)
        except (serial.SerialException, RuntimeError) as e:
            notify(f'Falha na comunicação com o ESP: {e}')

            return False, responses

        notify('O ESP não respondeu a tempo. Verifique o cabo e a alimentação.')

        return False, responses


def soft_reset_esp():
    """
    Envia Ctrl-D para forçar um soft reboot do MicroPython no ESP32.
    Funciona porque no REPL o Ctrl-D faz um soft reset.
    """
    with open('src/config/session_config.json', 'r', encoding='utf-8') as f:
        session = json.load(f)

    port = session.get('PORT')
    ser = serial.Serial(port, baudrate=115200, timeout=1)
    time.sleep(0.1)  # deixa a porta estabilizar
    ser.write(b'\x04')  # Ctrl-D
    ser.flush()
    ser.close()
