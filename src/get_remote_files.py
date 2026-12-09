import json
import subprocess
from datetime import datetime

from time import sleep

from src.interface.gui.temp_messages import TempAlert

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

    # TempAlert(master, 'Processando os resultados obtidos...')
    date = datetime.now().strftime('%Y-%m-%d_%H-%M')
    port = SESSION_CONFIG['PORT']
    tests_not_found = []
    participant_code = SESSION_CONFIG['PARTICIPANT_CODE'].lower()

    for stimulus in stimuli:

        try:
            command = f'venv\\Scripts\\ampy -p {port} get {stimulus}_simple_test.dat results\\trs_{stimulus[0:1]}_{participant_code}_{date}.dat'
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True
            )

            if result.returncode != 0:
                tests_not_found.append(f'{stimulus} simples')

            subprocess.run(
                f'venv\\Scripts\\ampy -p {port} rm {stimulus}_simple_test.dat',
                capture_output=True,
                text=True,
                shell=True
            )
        except Exception as e:
            alert(f'Erro: {e}')

        try:
            command = f'venv\\Scripts\\ampy -p {port} get {stimulus}_choice_test.dat results\\tre_{stimulus[0:1]}_{participant_code}_{date}.dat'
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                shell=True
            )

            if result.returncode != 0:
                tests_not_found.append(f'{stimulus} escolha.')

            subprocess.run(
                rf'venv\\Scripts\\ampy -p {port} rm {stimulus}_choice_test.dat',
                capture_output=True,
                text=True,
                shell=True
            )
        except Exception as e:
            alert(f'Erro: {e}')

    alert('Os arquivos resultantes dos testes estão na pasta "results".', duration=2000)
    sleep(2)
    alert(f'Arquivos dos seguintes testes não foram encontrados: {", ".join(tests_not_found)}.', duration=5000)
    sleep(5)

    return
