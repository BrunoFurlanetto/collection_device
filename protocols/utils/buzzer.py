"""
Controle dos buzzers passivos com PWM persistente.

No MicroPython 1.19.1 o construtor do PWM liga o canal com duty padrão de 50% antes de aplicar o duty pedido e, logo
após um reset, esse duty_u16=0 às vezes se perde: o buzzer fica preso em volume máximo (lido de volta como 32768 ou
262144) até uma nova escrita de duty no mesmo canal. Por isso:
    • Cada buzzer tem um único PWM, criado no boot do firmware (antes do fone ir para o participante) e reutilizado.
    • Todo desligamento é confirmado lendo o duty de volta do hardware e reaplicado quando necessário.
"""
from time import sleep_ms

from machine import Pin, PWM

FREQ = 500
# Tempo para o LEDC aplicar uma troca de duty (2,5 períodos a 500 Hz)
_SETTLE_MS = 5
_MAX_RETRIES = 10

_pwms = {}


def _force_off(pwm):
    """Zera o duty e confirma no hardware. Retorna True se o buzzer ficou em silêncio."""
    for attempt in range(_MAX_RETRIES):
        if attempt:
            # Escrita diferente antes do zero, para o driver não descartar uma escrita repetida
            pwm.duty_u16(1)
            sleep_ms(_SETTLE_MS)

        pwm.duty_u16(0)
        sleep_ms(_SETTLE_MS)

        if pwm.duty_u16() == 0:
            return True

    return False


def _create(port):
    Pin(port, Pin.OUT, value=0)
    sleep_ms(_SETTLE_MS)
    pwm = PWM(Pin(port), freq=FREQ, duty_u16=0)
    sleep_ms(_SETTLE_MS)
    _force_off(pwm)
    _pwms[port] = pwm

    return pwm


def init_all(ports_config):
    """Cria os PWMs dos dois buzzers já desligados. Chamado no boot do firmware."""
    for key in ('RIGHT_BUZZER', 'LEFT_BUZZER'):
        safe_buzzer_init(ports_config[key])


def safe_buzzer_init(port):
    """Retorna o PWM persistente do buzzer, garantidamente desligado."""
    pwm = _pwms.get(port)

    if pwm is None:
        return _create(port)

    _force_off(pwm)

    return pwm


def safe_buzzer_cleanup(buzzer, port):
    """
    Desliga o buzzer sem destruir o PWM. Se o hardware não aceitar o zero, desconecta o pino do PWM e força nível
    baixo; o PWM é recriado no próximo safe_buzzer_init.
    """
    if _force_off(buzzer):
        return

    try:
        buzzer.deinit()
    except Exception:
        ...

    _pwms.pop(port, None)
    Pin(port, Pin.OUT, value=0)
