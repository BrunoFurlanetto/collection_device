import json
import sys
import uselect
from machine import Pin

from protocols.auditory.familiarization import auditory_choice_familiarization, auditory_simple_familiarization
from protocols.auditory.main_test import auditory_choice_test, auditory_simple_test
from protocols.tactile.familiarization import tactile_choice_familiarization, tactile_simple_familiarization
from protocols.tactile.main_test import tactile_simple_test, tactile_choice_test
from protocols.visual.familiarization import visual_simple_familiarization, visual_choice_familiarization
from protocols.visual.main_test import visual_simple_test, visual_choice_test
from protocols.utils import buzzer

serialPoll = uselect.poll()
serialPoll.register(sys.stdin, uselect.POLLIN)

# Cria os PWMs dos buzzers uma única vez, já desligados, antes de qualquer protocolo
try:
    with open('config/ports_config.json', 'r') as f:
        buzzer.init_all(json.load(f))
except Exception as e:
    sys.print_exception(e)


# Protocolos por comando: 1º caractere (T = teste, F = familiarização), 2º a via, 3º o tipo (S = simples, senão escolha)
PROTOCOLS = {
    'T': {
        'V': (visual_simple_test, visual_choice_test),
        'A': (auditory_simple_test, auditory_choice_test),
        'T': (tactile_simple_test, tactile_choice_test),
    },
    'F': {
        'V': (visual_simple_familiarization, visual_choice_familiarization),
        'A': (auditory_simple_familiarization, auditory_choice_familiarization),
        'T': (tactile_simple_familiarization, tactile_choice_familiarization),
    },
}


def silence_outputs():
    """Desliga buzzers e vibracalls depois de um protocolo interrompido por exceção."""
    try:
        with open('config/ports_config.json', 'r') as f:
            ports = json.load(f)

        buzzer.init_all(ports)

        for key in ('RIGHT_VIBRACALL', 'LEFT_VIBRACALL'):
            Pin(ports[key], Pin.OUT, value=0)
    except Exception as e:
        sys.print_exception(e)


def handle_command(command):
    """
    Handle a command received over serial.

    :param command: (String) the command to handle
    """
    if not command:  # ignora None ou string vazia
        return

    cmd = command.strip()

    if len(cmd) < 3 or cmd[0] not in PROTOCOLS:
        sys.stdout.write("ERROR:UNKNOWN_COMMAND\n")

        return

    protocols = PROTOCOLS[cmd[0]].get(cmd[1])

    if protocols is None:
        sys.stdout.write("ERROR:INVALID_COMMAND\n")

        return

    protocol = protocols[0] if cmd[2] == 'S' else protocols[1]

    # Uma exceção no protocolo não pode derrubar o loop principal: a GUI recebe o erro em uma linha só e o ESP segue
    # respondendo aos próximos comandos
    try:
        protocol()
    except Exception as e:
        silence_outputs()
        message = '{}: {}'.format(type(e).__name__, e).replace('\r', ' ').replace('\n', ' ')
        sys.stdout.write('ERROR:{}\n'.format(message))

        return

    sys.stdout.write('SUCCESS\n')


def readSerial():
    """
    reads a single character over serial.

    :return: returns the character which was read, otherwise returns None
    """
    return sys.stdin.read(3) if serialPoll.poll(0) else None


# loop principal
while True:
    c = readSerial()
    if c is not None:
        handle_command(c)
