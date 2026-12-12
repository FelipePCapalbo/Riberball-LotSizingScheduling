import argparse
import json
import os
import shutil
from datetime import datetime

STAGE_MARGIN = 0.9

parser = argparse.ArgumentParser()
parser.add_argument('pastas', nargs='+')
parser.add_argument('--limite-semanal', type=int, default=600)
parser.add_argument('--limite-diario', type=int, default=300)
parser.add_argument('--aplicar', action='store_true')
dict_arguments = vars(parser.parse_args())

for str_folder in dict_arguments['pastas']:
    str_folder = os.path.abspath(str_folder)
    str_environment_path = os.path.join(str_folder, 'ambiente.json')
    with open(str_environment_path, encoding='utf-8') as file_environment:
        dict_environment = json.load(file_environment)
    str_archive_name = f"orcamento_{dict_environment['limite_semanal']}_{dict_environment['limite_diario']}"
    str_runs_directory = os.path.join(str_folder, 'execucoes')
    list_weekly_reruns = []
    list_daily_reruns = []
    for str_file in sorted(os.listdir(str_runs_directory)):
        with open(os.path.join(str_runs_directory, str_file), encoding='utf-8') as file_run:
            dict_run = json.load(file_run)
        bool_weekly_limited = False
        if dict_run['semanal'] is not None:
            for dict_report in dict_run['semanal']['stage_reports']:
                if dict_report['hit_time_limit']:
                    bool_weekly_limited = True
            if dict_run['parametros']['weekly_time_limit'] >= dict_arguments['limite_semanal']:
                bool_weekly_limited = False
        bool_daily_limited = False
        if dict_run['diario'] is not None and dict_run['parametros']['daily_time_limit'] > dict_arguments['limite_diario']:
            list_reports = dict_run['diario']['stage_reports']
            float_elapsed = 0.0
            int_stage = 0
            for dict_report in list_reports:
                int_new_stage_limit = int((dict_arguments['limite_diario'] - float_elapsed)
                                          / (len(list_reports) - int_stage))
                if dict_report['hit_time_limit'] or dict_report['seconds'] >= STAGE_MARGIN * int_new_stage_limit:
                    bool_daily_limited = True
                float_elapsed += dict_report['seconds']
                int_stage += 1
        if bool_weekly_limited:
            list_weekly_reruns.append(str_file.replace('.json', ''))
        elif bool_daily_limited:
            list_daily_reruns.append(str_file.replace('.json', ''))
    print(f"{os.path.basename(str_folder)}: {len(list_weekly_reruns)} pelo semanal, "
          f"{len(list_daily_reruns)} pelo diario, de {len(os.listdir(str_runs_directory))}")

    if dict_arguments['aplicar']:
        list_reruns = list_weekly_reruns + list_daily_reruns
        for str_subfolder in ['execucoes', 'logs']:
            os.makedirs(os.path.join(str_folder, str_archive_name, str_subfolder), exist_ok=True)
        for str_id in list_reruns:
            shutil.move(os.path.join(str_runs_directory, f'{str_id}.json'),
                        os.path.join(str_folder, str_archive_name, 'execucoes', f'{str_id}.json'))
            str_log_path = os.path.join(str_folder, 'logs', f'{str_id}.log')
            if os.path.exists(str_log_path):
                shutil.move(str_log_path, os.path.join(str_folder, str_archive_name, 'logs', f'{str_id}.log'))
        if 'orcamentos_anteriores' not in dict_environment:
            dict_environment['orcamentos_anteriores'] = []
        dict_environment['orcamentos_anteriores'].append({
            'pasta': str_archive_name, 'limite_semanal': dict_environment['limite_semanal'],
            'limite_diario': dict_environment['limite_diario'],
            'data': datetime.now().isoformat(timespec='seconds'),
            'refeitas_pelo_semanal': list_weekly_reruns, 'refeitas_pelo_diario': list_daily_reruns})
        dict_environment['limite_semanal'] = dict_arguments['limite_semanal']
        dict_environment['limite_diario'] = dict_arguments['limite_diario']
        dict_environment['situacao'] = 'aguardando_refazer'
        with open(str_environment_path, 'w', encoding='utf-8') as file_environment:
            json.dump(dict_environment, file_environment, indent=2, ensure_ascii=False)
