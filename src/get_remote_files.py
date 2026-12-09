import json
import os
from datetime import datetime

from time import sleep

from src.interface.gui.temp_messages import TempAlert
from src.serialcom.esp_files import EspFiles, EspError

stimuli = ['visual', 'auditory', 'tactile']
# from src.get_remote_files import get_test_files
# get_test_files('com5', 'jota', 'jota')


def get_test_files(master, alert=None):
    """
    Function responsible for taking the files from the microcontroller's memory and saving them in the local repository
    :param master: Tkinter window that owns the alerts
    :param alert: Callable(message, duration=...) that shows an alert; required when running outside the main thread,
        since Tkinter can only be used by the main thread
    :return: The function has no return
    """
    if alert is None:
        def alert(message, duration=3000):
            TempAlert(master, message, duration=duration)

    with open('src/config/session_config.json', 'r') as f:
        SESSION_CONFIG = json.load(f)

    date = datetime.now().strftime('%Y-%m-%d_%H-%M')
    port = SESSION_CONFIG['PORT']
    participant_code = SESSION_CONFIG['PARTICIPANT_CODE'].lower()
    tests_not_found = []
    os.makedirs('results', exist_ok=True)

    try:
        with EspFiles(port) as esp:
            remote_files = esp.listdir()

            for stimulus in stimuli:
                for test_type, prefix, label in (('simple', 'trs', 'simples'), ('choice', 'tre', 'escolha')):
                    remote = f'{stimulus}_{test_type}_test.dat'

                    if remote not in remote_files:
                        tests_not_found.append(f'{stimulus} {label}')

                        continue

                    local = os.path.join('results', f'{prefix}_{stimulus[0:1]}_{participant_code}_{date}.dat')

                    try:
                        data = esp.get(remote)

                        with open(local, 'wb') as f:
                            f.write(data)
                    except Exception as e:
                        alert(f'Erro ao buscar {remote}: {e}')
                        tests_not_found.append(f'{stimulus} {label}')

                        continue

                    # Só apaga do ESP depois que o arquivo foi salvo no computador
                    esp.remove(remote)
    except EspError as e:
        alert(f'Erro ao acessar o ESP: {e}\nOs arquivos continuam no ESP.', duration=5000)
        sleep(5)

        return

    alert('Os arquivos resultantes dos testes estão na pasta "results".', duration=2000)
    sleep(2)

    if tests_not_found:
        alert(f'Arquivos dos seguintes testes não foram encontrados: {", ".join(tests_not_found)}.', duration=5000)
        sleep(5)

    return
