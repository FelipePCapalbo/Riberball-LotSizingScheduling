import csv
import json
import os
import statistics

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_ROOT = os.path.join(ROOT_DIR, 'experimentos', 'escolha_maquina')
PRICES_FILE = os.path.join(RESULTS_ROOT, 'precos.csv')
TABLE_DIRECTORY = os.path.join(ROOT_DIR, 'dissertacao', 'dados', 'ambiente')
RUNS_PER_VARIANT = 149

SOLVERS = {
    'highs': {'nome': 'HiGHS', 'formulacao': 'quantidades contínuas', 'threads': 2},
    'highs_inteiro': {'nome': 'HiGHS', 'formulacao': 'quantidades inteiras', 'threads': 2},
    'scip': {'nome': 'SCIP', 'formulacao': 'quantidades contínuas', 'threads': 1},
    'cpsat': {'nome': 'CP-SAT', 'formulacao': 'quantidades inteiras', 'threads': 8},
}
FAMILIES = {
    'c4a': {'cpu': 'Google Axion (Neoverse V2)', 'arquitetura': 'Arm', 'smt': False},
    'n4a': {'cpu': 'Google Axion (Neoverse N3)', 'arquitetura': 'Arm', 'smt': False},
    't2d': {'cpu': 'AMD EPYC Milan', 'arquitetura': 'x86', 'smt': False},
    'c2d': {'cpu': 'AMD EPYC Milan', 'arquitetura': 'x86', 'smt': True},
    'c3d': {'cpu': 'AMD EPYC Genoa', 'arquitetura': 'x86', 'smt': True},
    'c4d': {'cpu': 'AMD EPYC Turin', 'arquitetura': 'x86', 'smt': True},
    'c4': {'cpu': 'Intel Xeon Emerald Rapids', 'arquitetura': 'x86', 'smt': True},
}


def format_decimal(float_value, int_digits):
    return f'{float_value:,.{int_digits}f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


dict_prices = {}
with open(PRICES_FILE, encoding='utf-8') as file_prices:
    for dict_price in csv.DictReader(file_prices, delimiter=';'):
        dict_prices[dict_price['maquina']] = dict_price

list_machine_rows = []
list_run_rows = []
dict_machine_specs = {}
for str_solver in SOLVERS:
    str_solver_directory = os.path.join(RESULTS_ROOT, str_solver)
    if os.path.isdir(str_solver_directory):
        for str_machine_type in sorted(os.listdir(str_solver_directory)):
            str_machine_directory = os.path.join(str_solver_directory, str_machine_type)
            str_jobs_directory = os.path.join(str_machine_directory, 'jobs')
            str_first_job = sorted(os.listdir(str_jobs_directory))[0]
            with open(os.path.join(str_jobs_directory, str_first_job, 'meta.json'), encoding='utf-8') as file_done:
                dict_done = json.load(file_done)
            str_family = str_machine_type.split('-')[0]
            int_vcpus = int(str_machine_type.split('-')[-1])
            int_physical_cores = int_vcpus
            if FAMILIES[str_family]['smt']:
                int_physical_cores = int_vcpus // 2
            float_spot_core_hour = float(dict_prices[str_machine_type]['spot_hora']) / int_physical_cores
            float_on_demand_core_hour = float(dict_prices[str_machine_type]['sob_demanda_hora']) / int_physical_cores
            dict_machine_specs[str_machine_type] = {
                'maquina': str_machine_type,
                'cpu': FAMILIES[str_family]['cpu'],
                'cpu_reportada': dict_done['cpu_model'],
                'arquitetura': FAMILIES[str_family]['arquitetura'],
                'vcpus': int_vcpus,
                'nucleos_fisicos': int_physical_cores,
                'regiao': dict_prices[str_machine_type]['regiao'],
                'spot_nucleo_hora': float_spot_core_hour,
                'sob_demanda_nucleo_hora': float_on_demand_core_hour,
            }

            list_machine_run_rows = []
            for str_job_id in sorted(os.listdir(str_jobs_directory)):
                str_job_directory = os.path.join(str_jobs_directory, str_job_id)
                with open(os.path.join(str_job_directory, 'meta.json'), encoding='utf-8') as file_meta:
                    dict_meta = json.load(file_meta)
                str_results_directory = os.path.join(str_job_directory, 'rodada', 'execucoes')
                str_result_file = sorted(os.listdir(str_results_directory))[0]
                with open(os.path.join(str_results_directory, str_result_file), encoding='utf-8') as file_result:
                    dict_result = json.load(file_result)
                float_optimal_seconds = 0.0
                for str_level in ['semanal', 'diario']:
                    if dict_result[str_level] is not None:
                        for dict_stage in dict_result[str_level]['stage_reports']:
                            if dict_stage['status'] == 'Optimal' and not dict_stage['hit_time_limit']:
                                float_optimal_seconds += dict_stage['seconds']
                dict_cost_stage = dict_result['semanal']['stage_reports'][-1]
                float_nodes_per_second = None
                if dict_cost_stage['nodes'] is not None:
                    float_nodes_per_second = dict_cost_stage['nodes'] / dict_cost_stage['seconds']
                str_daily_status = 'Nao executado'
                if dict_result['diario'] is not None:
                    str_daily_status = dict_result['diario']['status']
                bool_daily_optimal = str_daily_status == 'Optimal'
                dict_run_row = {
                    'resolvedor': str_solver,
                    'maquina': str_machine_type,
                    'execucao': str_job_id,
                    'semente': dict_result['semente_solver'],
                    'segundos_totais': dict_meta['wall_seconds'],
                    'segundos_estagios_otimos': float_optimal_seconds,
                    'semanal_status': dict_result['semanal']['status'],
                    'semanal_custo': dict_cost_stage['objective'],
                    'semanal_limitante': dict_cost_stage['bound'],
                    'semanal_gap': dict_cost_stage['gap'],
                    'semanal_nos_por_segundo': float_nodes_per_second,
                    'diario_status': str_daily_status,
                    'diario_otimo': bool_daily_optimal,
                }
                list_machine_run_rows.append(dict_run_row)
                list_run_rows.append(dict_run_row)

            list_wall_seconds = []
            list_optimal_seconds = []
            list_costs = []
            list_gaps = []
            list_nodes_per_second = []
            int_daily_optimal = 0
            for dict_run_row in list_machine_run_rows:
                list_wall_seconds.append(dict_run_row['segundos_totais'])
                list_optimal_seconds.append(dict_run_row['segundos_estagios_otimos'])
                list_costs.append(dict_run_row['semanal_custo'])
                list_gaps.append(dict_run_row['semanal_gap'])
                if dict_run_row['semanal_nos_por_segundo'] is not None:
                    list_nodes_per_second.append(dict_run_row['semanal_nos_por_segundo'])
                if dict_run_row['diario_otimo']:
                    int_daily_optimal += 1
            float_nodes_per_second = None
            if len(list_nodes_per_second) > 0:
                float_nodes_per_second = statistics.median(list_nodes_per_second)
            int_threads = SOLVERS[str_solver]['threads']
            float_wall_seconds = statistics.median(list_wall_seconds)
            float_run_cost = float_spot_core_hour * int_threads * float_wall_seconds / 3600
            float_run_cost_on_demand = float_on_demand_core_hour * int_threads * float_wall_seconds / 3600
            list_machine_rows.append({
                'resolvedor': str_solver,
                'maquina': str_machine_type,
                'cpu_reportada': dict_done['cpu_model'],
                'regiao_execucao': dict_done['zone'],
                'execucoes': len(list_machine_run_rows),
                'threads_por_execucao': int_threads,
                'segundos_totais_mediana': float_wall_seconds,
                'segundos_estagios_otimos_mediana': statistics.median(list_optimal_seconds),
                'semanal_custo_mediana': statistics.median(list_costs),
                'semanal_custo_minimo': min(list_costs),
                'semanal_custo_maximo': max(list_costs),
                'semanal_gap_mediana': statistics.median(list_gaps),
                'semanal_nos_por_segundo_mediana': float_nodes_per_second,
                'diario_otimos': int_daily_optimal,
                'spot_nucleo_hora': float_spot_core_hour,
                'custo_execucao_spot': float_run_cost,
                'custo_execucao_sob_demanda': float_run_cost_on_demand,
                'custo_variante_spot': float_run_cost * RUNS_PER_VARIANT,
                'custo_variante_sob_demanda': float_run_cost_on_demand * RUNS_PER_VARIANT,
            })

float_best_cost = None
for dict_run_row in list_run_rows:
    if float_best_cost is None or dict_run_row['semanal_custo'] < float_best_cost:
        float_best_cost = dict_run_row['semanal_custo']
dict_fastest_by_solver = {}
for dict_machine_row in list_machine_rows:
    str_solver = dict_machine_row['resolvedor']
    float_seconds = dict_machine_row['segundos_estagios_otimos_mediana']
    if str_solver not in dict_fastest_by_solver or float_seconds < dict_fastest_by_solver[str_solver]:
        dict_fastest_by_solver[str_solver] = float_seconds
for dict_machine_row in list_machine_rows:
    dict_machine_row['gap_primal_mediana'] = (dict_machine_row['semanal_custo_mediana'] - float_best_cost) / float_best_cost
    dict_machine_row['tempo_relativo'] = (dict_machine_row['segundos_estagios_otimos_mediana']
                                          / dict_fastest_by_solver[dict_machine_row['resolvedor']])
    dict_machine_row['custo_trabalho_fixo'] = (dict_machine_row['spot_nucleo_hora']
                                               * dict_machine_row['threads_por_execucao']
                                               * dict_machine_row['segundos_estagios_otimos_mediana'] / 3600)
for dict_run_row in list_run_rows:
    dict_run_row['gap_primal'] = (dict_run_row['semanal_custo'] - float_best_cost) / float_best_cost

list_sortable_rows = []
for int_index in range(len(list_machine_rows)):
    list_sortable_rows.append((list(SOLVERS).index(list_machine_rows[int_index]['resolvedor']),
                               list_machine_rows[int_index]['custo_trabalho_fixo'], int_index))
list_sortable_rows.sort()
list_sorted_machine_rows = []
for tuple_sortable_row in list_sortable_rows:
    list_sorted_machine_rows.append(list_machine_rows[tuple_sortable_row[2]])
list_machine_rows = list_sorted_machine_rows

list_spec_sortable = []
for str_machine_type in dict_machine_specs:
    list_spec_sortable.append((dict_machine_specs[str_machine_type]['spot_nucleo_hora'], str_machine_type))
list_spec_sortable.sort()

os.makedirs(TABLE_DIRECTORY, exist_ok=True)
with open(os.path.join(TABLE_DIRECTORY, 'maquinas.csv'), 'w', encoding='utf-8', newline='') as file_csv:
    writer = csv.DictWriter(file_csv, fieldnames=list(list_machine_rows[0].keys()), delimiter=';')
    writer.writeheader()
    for dict_machine_row in list_machine_rows:
        writer.writerow(dict_machine_row)
with open(os.path.join(TABLE_DIRECTORY, 'execucoes.csv'), 'w', encoding='utf-8', newline='') as file_csv:
    writer = csv.DictWriter(file_csv, fieldnames=list(list_run_rows[0].keys()), delimiter=';')
    writer.writeheader()
    for dict_run_row in list_run_rows:
        writer.writerow(dict_run_row)

list_machine_lines = ['\\begin{tabular}{@{}llcrrrr@{}}', '\\toprule',
                      ' & & & & & \\multicolumn{2}{c}{US\\$ por núcleo-hora} \\\\', '\\cmidrule(lr){6-7}',
                      'Máquina & Processador & Arquitetura & Núcleos & vCPU & \\textit{Spot} & Sob demanda \\\\',
                      '\\midrule']
for tuple_spec in list_spec_sortable:
    dict_spec = dict_machine_specs[tuple_spec[1]]
    list_machine_lines.append(f"\\texttt{{{dict_spec['maquina']}}} & {dict_spec['cpu']} & "
                              f"{dict_spec['arquitetura']} & {dict_spec['nucleos_fisicos']} & {dict_spec['vcpus']} & "
                              f"{format_decimal(dict_spec['spot_nucleo_hora'], 4)} & "
                              f"{format_decimal(dict_spec['sob_demanda_nucleo_hora'], 4)} \\\\")
list_machine_lines.extend(['\\bottomrule', '\\end{tabular}'])
with open(os.path.join(TABLE_DIRECTORY, 'tabela_maquinas.tex'), 'w', encoding='utf-8') as file_table:
    file_table.write('\n'.join(list_machine_lines) + '\n')

list_result_lines = ['\\begin{tabular}{@{}lrrrrrr@{}}', '\\toprule',
                     ' & \\multicolumn{2}{c}{Estágios ótimos} & \\multicolumn{3}{c}{Estágio de custo semanal} & \\\\',
                     '\\cmidrule(lr){2-3}\\cmidrule(lr){4-6}',
                     'Máquina & Segundos & Relativo & Nós/s & \\textit{Gap} & \\textit{Gap} primal & '
                     'US\\$/execução \\\\']
str_current_solver = ''
for dict_machine_row in list_machine_rows:
    if dict_machine_row['resolvedor'] != 'highs':
        continue
    if dict_machine_row['resolvedor'] != str_current_solver:
        str_current_solver = dict_machine_row['resolvedor']
        list_result_lines.append('\\midrule')
        list_result_lines.append(f"\\multicolumn{{7}}{{@{{}}l}}{{\\textit{{{SOLVERS[str_current_solver]['nome']}, "
                                 f"{SOLVERS[str_current_solver]['formulacao']}, "
                                 f"{SOLVERS[str_current_solver]['threads']} thread(s) por execução}}}} \\\\")
    str_nodes = '--'
    if dict_machine_row['semanal_nos_por_segundo_mediana'] is not None:
        str_nodes = format_decimal(dict_machine_row['semanal_nos_por_segundo_mediana'], 0)
    list_result_lines.append(f"\\texttt{{{dict_machine_row['maquina']}}} & "
                             f"{format_decimal(dict_machine_row['segundos_estagios_otimos_mediana'], 1)} & "
                             f"{format_decimal(dict_machine_row['tempo_relativo'], 2)} & {str_nodes} & "
                             f"{format_decimal(100 * dict_machine_row['semanal_gap_mediana'], 2)}\\% & "
                             f"{format_decimal(100 * dict_machine_row['gap_primal_mediana'], 2)}\\% & "
                             f"{format_decimal(dict_machine_row['custo_execucao_spot'], 4)} \\\\")
list_result_lines.extend(['\\bottomrule', '\\end{tabular}'])
with open(os.path.join(TABLE_DIRECTORY, 'tabela_desempenho_maquinas.tex'), 'w', encoding='utf-8') as file_table:
    file_table.write('\n'.join(list_result_lines) + '\n')

list_combination_lines = ['\\begin{tabular}{@{}llrrrrrr@{}}', '\\toprule',
                          ' & & & & \\multicolumn{3}{c}{\\textit{Gap} primal} & \\\\',
                          '\\cmidrule(lr){5-7}',
                          '\\textit{Solver} & Quantidades & Execuções & Estágios ótimos (s) & Mediana & Mínimo & Máximo & '
                          '\\textit{Gap} \\\\', '\\midrule']
for str_solver in SOLVERS:
    list_primal_gaps = []
    list_optimal_seconds = []
    list_bound_gaps = []
    for dict_run_row in list_run_rows:
        if dict_run_row['resolvedor'] == str_solver:
            list_primal_gaps.append(dict_run_row['gap_primal'])
            list_optimal_seconds.append(dict_run_row['segundos_estagios_otimos'])
            list_bound_gaps.append(dict_run_row['semanal_gap'])
    if len(list_primal_gaps) > 0:
        list_combination_lines.append(f"{SOLVERS[str_solver]['nome']} & {SOLVERS[str_solver]['formulacao'].split()[-1]} & "
                                      f"{len(list_primal_gaps)} & "
                                      f"{format_decimal(statistics.median(list_optimal_seconds), 1)} & "
                                      f"{format_decimal(100 * statistics.median(list_primal_gaps), 2)}\\% & "
                                      f"{format_decimal(100 * min(list_primal_gaps), 2)}\\% & "
                                      f"{format_decimal(100 * max(list_primal_gaps), 2)}\\% & "
                                      f"{format_decimal(100 * statistics.median(list_bound_gaps), 2)}\\% \\\\")
list_combination_lines.extend(['\\bottomrule', '\\end{tabular}'])
with open(os.path.join(TABLE_DIRECTORY, 'tabela_combinacoes.tex'), 'w', encoding='utf-8') as file_table:
    file_table.write('\n'.join(list_combination_lines) + '\n')

for dict_machine_row in list_machine_rows:
    print(f"{dict_machine_row['resolvedor']:13} {dict_machine_row['maquina']:16} n={dict_machine_row['execucoes']} "
          f"otimos={dict_machine_row['segundos_estagios_otimos_mediana']:7.1f}s rel={dict_machine_row['tempo_relativo']:.2f} "
          f"nos/s={dict_machine_row['semanal_nos_por_segundo_mediana']} "
          f"gap={100 * dict_machine_row['semanal_gap_mediana']:.2f}% "
          f"gap_primal={100 * dict_machine_row['gap_primal_mediana']:.3f}% "
          f"[{dict_machine_row['semanal_custo_minimo']:.0f}-{dict_machine_row['semanal_custo_maximo']:.0f}] "
          f"diario_otimos={dict_machine_row['diario_otimos']} "
          f"US$/exec={dict_machine_row['custo_execucao_spot']:.4f} US$/variante={dict_machine_row['custo_variante_spot']:.2f} "
          f"sob_demanda/variante={dict_machine_row['custo_variante_sob_demanda']:.2f} "
          f"trabalho_fixo={1000 * dict_machine_row['custo_trabalho_fixo']:.3f}m")
