import argparse
import csv
import json
import math
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_RESULTS_ROOT = os.path.join(ROOT_DIR, 'experimentos', 'esforco_computacional')
CHART_DIRECTORY = os.path.join(ROOT_DIR, 'dissertacao', 'dados', 'esforco')
REFERENCE_VARIANT = 'formulacao'
SECONDS_SHIFT = 1.0
TIE_TOLERANCE = 1e-6

FACTOR_LABELS = {
    'maquinas': 'Máquinas ativas',
    'baloes': 'Balões',
    'cores': 'Cores por balão',
    'flexibilidade': 'Pares máquina-balão',
    'demanda': 'Demanda',
    'estoque': 'Estoque inicial',
    'capacidade': 'Capacidade',
    'setup': 'Tempos de setup',
    'duas_cores': 'Máquinas de duas cores',
    'horizonte': 'Horizonte',
    'congeladas': 'Semanas detalhadas',
}
TECHNIQUE_LABELS = {
    'formulacao': 'Resolução direta',
    'rf_tempo': 'RF-FO por tempo',
    'rf_maquina': 'RF-FO por máquina',
    'rf_produto': 'RF-FO por produto',
    'preprocessamento': 'Pré-processamento',
    'warm_start': 'Solução inicial',
    'cascata': 'Solução inicial por prioridade',
}
EXACT_VARIANTS = ['formulacao', 'preprocessamento', 'warm_start', 'cascata']
LEVELS = ['semanal', 'diario']


def read_numeric(str_value):
    float_value = None
    if str_value not in (None, '', 'None'):
        float_value = float(str_value)
    return float_value


def shifted_geometric_mean(list_values):
    float_log_sum = 0.0
    for float_value in list_values:
        float_log_sum += math.log(float_value + SECONDS_SHIFT)
    return math.exp(float_log_sum / len(list_values)) - SECONDS_SHIFT


def read_vector(str_values):
    list_vector = []
    for str_value in str_values.split('|'):
        list_vector.append(read_numeric(str_value))
    return list_vector


def values_tie(float_first, float_second):
    bool_tie = False
    if float_first is None and float_second is None:
        bool_tie = True
    elif float_first is not None and float_second is not None:
        float_scale = max(1.0, abs(float_first), abs(float_second))
        if abs(float_first - float_second) <= TIE_TOLERANCE * float_scale:
            bool_tie = True
    return bool_tie


def compare_vectors(list_first, list_second):
    int_result = 0
    int_stage = 0
    while int_result == 0 and int_stage < len(list_first):
        float_first = list_first[int_stage]
        float_second = list_second[int_stage]
        if not values_tie(float_first, float_second):
            if float_first is None:
                int_result = 1
            elif float_second is None:
                int_result = -1
            elif float_first < float_second:
                int_result = -1
            else:
                int_result = 1
        int_stage += 1
    return int_result


def format_decimal(float_value, int_digits):
    return f'{float_value:.{int_digits}f}'.replace('.', ',')


def write_table(str_path, list_columns, list_rows):
    with open(str_path, 'w', encoding='utf-8', newline='') as file_csv:
        writer = csv.writer(file_csv, delimiter=';')
        writer.writerow(list_columns)
        for list_row in list_rows:
            list_formatted = []
            for value_cell in list_row:
                if value_cell is None:
                    list_formatted.append('nan')
                elif isinstance(value_cell, float):
                    list_formatted.append(f'{value_cell:.6g}')
                else:
                    list_formatted.append(value_cell)
            writer.writerow(list_formatted)


parser = argparse.ArgumentParser()
parser.add_argument('--saida', default=DEFAULT_RESULTS_ROOT)
parser.add_argument('--referencia', default=REFERENCE_VARIANT)
parser.add_argument('--maquina', default=None)
parser.add_argument('--incluir-rapidas', action='store_true')
parser.add_argument('--incluir-parciais', action='store_true')
dict_arguments = vars(parser.parse_args())
str_results_root = os.path.abspath(dict_arguments['saida'])
str_reference_variant = dict_arguments['referencia']
os.makedirs(CHART_DIRECTORY, exist_ok=True)

with open(os.path.join(str_results_root, 'plano.json'), encoding='utf-8') as file_plan:
    dict_plan = json.load(file_plan)

str_runs_root = os.path.join(str_results_root, 'rodadas')
dict_variant_rows = {}
dict_variant_folder = {}
for str_name in sorted(os.listdir(str_runs_root)):
    str_environment_path = os.path.join(str_runs_root, str_name, 'ambiente.json')
    str_csv_path = os.path.join(str_runs_root, str_name, 'resultados.csv')
    if os.path.exists(str_environment_path) and os.path.exists(str_csv_path):
        with open(str_environment_path, encoding='utf-8') as file_environment:
            dict_environment = json.load(file_environment)
        bool_selected = True
        if 'bateria' in dict_environment and dict_environment['bateria'] != 'esforco':
            bool_selected = False
        if dict_environment['rapido'] and not dict_arguments['incluir_rapidas']:
            bool_selected = False
        if dict_arguments['maquina'] is not None and dict_environment['maquina'] != dict_arguments['maquina']:
            bool_selected = False
        if dict_environment.get('situacao') != 'concluida' and not dict_arguments['incluir_parciais']:
            bool_selected = False
        if bool_selected:
            list_rows = []
            with open(str_csv_path, encoding='utf-8') as file_csv:
                for dict_row in csv.DictReader(file_csv, delimiter=';'):
                    list_rows.append(dict_row)
            dict_variant_rows[dict_environment['variante']] = list_rows
            dict_variant_folder[dict_environment['variante']] = str_name
for str_variant in dict_variant_folder:
    print(f'{str_variant}: rodadas/{dict_variant_folder[str_variant]} ({len(dict_variant_rows[str_variant])} execucoes)')

list_reference_rows = dict_variant_rows[str_reference_variant]

dict_baseline_seconds = {}
list_noise_rows = []
for str_level in LEVELS:
    list_baseline_seconds = []
    list_baseline_gaps = []
    for dict_row in list_reference_rows:
        if dict_row['fase'] == 'base' and read_numeric(dict_row[f'{str_level}_segundos']) is not None:
            list_baseline_seconds.append(read_numeric(dict_row[f'{str_level}_segundos']))
            list_baseline_gaps.append(read_numeric(dict_row[f'{str_level}_gap_max']))
    list_baseline_seconds.sort()
    list_baseline_gaps.sort()
    dict_baseline_seconds[str_level] = list_baseline_seconds[len(list_baseline_seconds) // 2]
    list_noise_rows.append([str_level, dict_baseline_seconds[str_level], list_baseline_seconds[0],
                            list_baseline_seconds[-1], list_baseline_gaps[len(list_baseline_gaps) // 2],
                            list_baseline_gaps[0], list_baseline_gaps[-1]])
write_table(os.path.join(CHART_DIRECTORY, 'ruido_base.csv'),
            ['nivel', 'segundos_mediana', 'segundos_min', 'segundos_max', 'gap_mediana', 'gap_min', 'gap_max'],
            list_noise_rows)

list_tornado_rows = []
for dict_factor in dict_plan['fatores']:
    str_factor = dict_factor['name']
    list_ofat_rows = []
    for value_level in dict_factor['levels']:
        list_level_rows = []
        if value_level == dict_factor['baseline']:
            for dict_row in list_reference_rows:
                if dict_row['fase'] == 'base' and dict_row['semente_solver'] == '0':
                    list_level_rows.append(dict_row)
        else:
            for dict_row in list_reference_rows:
                if (dict_row['fase'] == 'ofat' and dict_row['fator_a'] == str_factor
                        and float(dict_row['nivel_a']) == float(value_level)):
                    list_level_rows.append(dict_row)
        if len(list_level_rows) > 0:
            list_cells = [value_level, 0]
            if value_level == dict_factor['baseline']:
                list_cells[1] = 1
            for str_level in LEVELS:
                list_seconds = []
                list_nodes = []
                float_worst_gap = None
                int_hit_limit = 0
                for dict_row in list_level_rows:
                    float_seconds = read_numeric(dict_row[f'{str_level}_segundos'])
                    if float_seconds is not None:
                        list_seconds.append(float_seconds)
                        if read_numeric(dict_row[f'{str_level}_nos']) is not None:
                            list_nodes.append(read_numeric(dict_row[f'{str_level}_nos']))
                        float_gap = read_numeric(dict_row[f'{str_level}_gap_max'])
                        if float_gap is not None and (float_worst_gap is None or float_gap > float_worst_gap):
                            float_worst_gap = float_gap
                        if dict_row[f'{str_level}_bateu_limite'] == 'True':
                            int_hit_limit += 1
                float_level_seconds = None
                float_level_nodes = None
                float_limit_marker = None
                if len(list_seconds) > 0:
                    float_level_seconds = shifted_geometric_mean(list_seconds)
                    if int_hit_limit > 0:
                        float_limit_marker = float_level_seconds
                if len(list_nodes) > 0:
                    float_level_nodes = shifted_geometric_mean(list_nodes)
                list_cells.append(float_level_seconds)
                list_cells.append(float_level_nodes)
                list_cells.append(float_worst_gap)
                list_cells.append(float_limit_marker)
                list_cells.append(int_hit_limit)
                list_cells.append(len(list_seconds))
            list_ofat_rows.append(list_cells)
    list_columns = ['nivel', 'base']
    for str_level in LEVELS:
        list_columns.append(f'{str_level}_segundos')
        list_columns.append(f'{str_level}_nos')
        list_columns.append(f'{str_level}_gap')
        list_columns.append(f'{str_level}_limite')
        list_columns.append(f'{str_level}_no_limite')
        list_columns.append(f'{str_level}_execucoes')
    write_table(os.path.join(CHART_DIRECTORY, f'ofat_{str_factor}.csv'), list_columns, list_ofat_rows)

    list_tornado_cells = [FACTOR_LABELS[str_factor]]
    int_column = 2
    for str_level in LEVELS:
        float_low = None
        float_high = None
        float_worst_gap = None
        for list_cells in list_ofat_rows:
            if list_cells[int_column] is not None:
                if float_low is None or list_cells[int_column] < float_low:
                    float_low = list_cells[int_column]
                if float_high is None or list_cells[int_column] > float_high:
                    float_high = list_cells[int_column]
            if list_cells[int_column + 2] is not None:
                if float_worst_gap is None or list_cells[int_column + 2] > float_worst_gap:
                    float_worst_gap = list_cells[int_column + 2]
        list_tornado_cells.append(float_low)
        list_tornado_cells.append(float_high)
        list_tornado_cells.append(float_worst_gap)
        int_column += 6
    list_tornado_rows.append(list_tornado_cells)

list_sorted_tornado = []
list_remaining = list(list_tornado_rows)
while len(list_remaining) > 0:
    list_smallest = list_remaining[0]
    for list_candidate in list_remaining:
        float_candidate_range = (math.log10(list_candidate[5] + SECONDS_SHIFT)
                                 - math.log10(list_candidate[4] + SECONDS_SHIFT))
        float_smallest_range = (math.log10(list_smallest[5] + SECONDS_SHIFT)
                                - math.log10(list_smallest[4] + SECONDS_SHIFT))
        if float_candidate_range < float_smallest_range:
            list_smallest = list_candidate
    list_sorted_tornado.append(list_smallest)
    list_remaining.remove(list_smallest)
list_tornado_output = []
int_position = 0
for list_cells in list_sorted_tornado:
    list_output = [int_position, list_cells[0]]
    for int_cell in [1, 4]:
        float_low = list_cells[int_cell]
        float_high = list_cells[int_cell + 1]
        float_center = math.sqrt(float_low * float_high)
        list_output.append(float_low)
        list_output.append(float_high)
        list_output.append(float_center)
        list_output.append(float_high - float_center)
        list_output.append(float_center - float_low)
        list_output.append(list_cells[int_cell + 2])
    list_tornado_output.append(list_output)
    int_position += 1
list_tornado_columns = ['posicao', 'rotulo']
for str_level in LEVELS:
    for str_suffix in ['min', 'max', 'centro', 'mais', 'menos', 'gap_max']:
        list_tornado_columns.append(f'{str_level}_{str_suffix}')
write_table(os.path.join(CHART_DIRECTORY, 'tornado.csv'), list_tornado_columns, list_tornado_output)
write_table(os.path.join(CHART_DIRECTORY, 'tornado_base.csv'), ['nivel', 'segundos'],
            [['semanal', dict_baseline_seconds['semanal']], ['diario', dict_baseline_seconds['diario']]])

int_grid = 0
for list_grid in dict_plan['grades']:
    int_grid += 1
    str_factor_a = list_grid[0][0]
    str_factor_b = list_grid[1][0]
    list_grid_rows = []
    int_index_b = 0
    for value_level_b in list_grid[1][1]:
        int_index_a = 0
        for value_level_a in list_grid[0][1]:
            dict_found = None
            for dict_row in list_reference_rows:
                if (dict_row['fase'] == 'grade' and dict_row['fator_a'] == str_factor_a
                        and dict_row['fator_b'] == str_factor_b
                        and float(dict_row['nivel_a']) == float(value_level_a)
                        and float(dict_row['nivel_b']) == float(value_level_b)):
                    dict_found = dict_row
            list_cells = [int_index_a, int_index_b, value_level_a, value_level_b]
            for str_level in LEVELS:
                float_seconds = None
                float_gap = None
                int_hit_limit = 0
                if dict_found is not None:
                    float_seconds = read_numeric(dict_found[f'{str_level}_segundos'])
                    float_gap = read_numeric(dict_found[f'{str_level}_gap_max'])
                    if dict_found[f'{str_level}_bateu_limite'] == 'True':
                        int_hit_limit = 1
                str_label = ''
                if float_seconds is None:
                    list_cells.append(None)
                    list_cells.append(None)
                else:
                    list_cells.append(float_seconds)
                    list_cells.append(math.log10(float_seconds + SECONDS_SHIFT))
                    if float_seconds < 9.95:
                        str_label = format_decimal(float_seconds, 1)
                    else:
                        str_label = str(int(round(float_seconds)))
                    if int_hit_limit == 1:
                        str_label = f'{str_label}*'
                list_cells.append(float_gap)
                list_cells.append(int_hit_limit)
                list_cells.append(str_label)
            list_grid_rows.append(list_cells)
            int_index_a += 1
        int_index_b += 1
    list_grid_columns = ['i', 'j', 'nivel_a', 'nivel_b']
    for str_level in LEVELS:
        list_grid_columns.append(f'{str_level}_segundos')
        list_grid_columns.append(f'{str_level}_log_segundos')
        list_grid_columns.append(f'{str_level}_gap')
        list_grid_columns.append(f'{str_level}_no_limite')
        list_grid_columns.append(f'{str_level}_rotulo')
    write_table(os.path.join(CHART_DIRECTORY, f'grade_{int_grid}_{str_factor_a}_{str_factor_b}.csv'),
                list_grid_columns, list_grid_rows)

list_size_rows = []
for dict_row in list_reference_rows:
    list_cells = [dict_row['id']]
    for str_level in LEVELS:
        list_cells.append(read_numeric(dict_row[f'{str_level}_binarias']))
        list_cells.append(read_numeric(dict_row[f'{str_level}_segundos']))
        list_cells.append(read_numeric(dict_row[f'{str_level}_nos']))
    list_size_rows.append(list_cells)
write_table(os.path.join(CHART_DIRECTORY, 'tamanho.csv'),
            ['id', 'semanal_binarias', 'semanal_segundos', 'semanal_nos', 'diario_binarias', 'diario_segundos',
             'diario_nos'], list_size_rows)

list_compared_variants = []
for str_variant in TECHNIQUE_LABELS:
    if str_variant in dict_variant_rows:
        list_compared_variants.append(str_variant)
dict_rows_by_variant_id = {}
for str_variant in list_compared_variants:
    dict_rows_by_variant_id[str_variant] = {}
    for dict_row in dict_variant_rows[str_variant]:
        dict_rows_by_variant_id[str_variant][dict_row['id']] = dict_row
list_common_ids = []
for dict_row in list_reference_rows:
    bool_everywhere = True
    for str_variant in list_compared_variants:
        if dict_row['id'] not in dict_rows_by_variant_id[str_variant]:
            bool_everywhere = False
    if bool_everywhere:
        list_common_ids.append(dict_row['id'])

str_comparison_directory = os.path.join(str_results_root, 'comparativo')
os.makedirs(str_comparison_directory, exist_ok=True)
dict_summary = {}
list_summary_rows = []
for str_level in LEVELS:
    dict_summary[str_level] = {}
    dict_best_vector = {}
    dict_best_bound = {}
    for str_id in list_common_ids:
        list_best = None
        for str_variant in list_compared_variants:
            list_vector = read_vector(dict_rows_by_variant_id[str_variant][str_id][f'{str_level}_objetivos'])
            if list_best is None or compare_vectors(list_vector, list_best) < 0:
                list_best = list_vector
        dict_best_vector[str_id] = list_best
        int_last = len(list_best) - 1
        float_bound = None
        for str_variant in list_compared_variants:
            if str_variant in EXACT_VARIANTS:
                dict_row = dict_rows_by_variant_id[str_variant][str_id]
                list_vector = read_vector(dict_row[f'{str_level}_objetivos'])
                list_bounds = read_vector(dict_row[f'{str_level}_limitantes'])
                if compare_vectors(list_vector[:int_last], list_best[:int_last]) == 0:
                    if list_bounds[int_last] is not None:
                        if float_bound is None or list_bounds[int_last] > float_bound:
                            float_bound = list_bounds[int_last]
        dict_best_bound[str_id] = float_bound

    for str_variant in list_compared_variants:
        list_seconds = []
        list_nodes = []
        list_time_ratios = []
        list_primal_gaps = []
        int_optimal = 0
        int_hit_limit = 0
        int_best = 0
        int_worse_priority = 0
        for str_id in list_common_ids:
            dict_row = dict_rows_by_variant_id[str_variant][str_id]
            dict_reference = dict_rows_by_variant_id[str_reference_variant][str_id]
            float_seconds = read_numeric(dict_row[f'{str_level}_segundos'])
            list_seconds.append(float_seconds)
            if read_numeric(dict_row[f'{str_level}_nos']) is not None:
                list_nodes.append(read_numeric(dict_row[f'{str_level}_nos']))
            list_time_ratios.append((float_seconds + SECONDS_SHIFT)
                                    / (read_numeric(dict_reference[f'{str_level}_segundos']) + SECONDS_SHIFT))
            if dict_row[f'{str_level}_status'] == 'Optimal':
                int_optimal += 1
            if dict_row[f'{str_level}_bateu_limite'] == 'True':
                int_hit_limit += 1
            if str_level == 'semanal':
                list_vector = read_vector(dict_row[f'{str_level}_objetivos'])
                list_best = dict_best_vector[str_id]
                int_last = len(list_best) - 1
                if compare_vectors(list_vector, list_best) == 0:
                    int_best += 1
                if compare_vectors(list_vector[:int_last], list_best[:int_last]) != 0:
                    int_worse_priority += 1
                elif list_vector[int_last] is not None and dict_best_bound[str_id] is not None:
                    float_objective = list_vector[int_last]
                    float_gap = 0.0
                    if abs(float_objective) > 1e-9:
                        float_gap = max(0.0, (float_objective - dict_best_bound[str_id]) / abs(float_objective))
                    list_primal_gaps.append(float_gap)
        float_log_ratio = 0.0
        for float_ratio in list_time_ratios:
            float_log_ratio += math.log(float_ratio)
        float_mean_gap = None
        if len(list_primal_gaps) > 0:
            float_mean_gap = 0.0
            for float_gap in list_primal_gaps:
                float_mean_gap += float_gap
            float_mean_gap = float_mean_gap / len(list_primal_gaps)
        float_nodes = None
        if len(list_nodes) > 0:
            float_nodes = shifted_geometric_mean(list_nodes)
        if str_level != 'semanal':
            int_best = None
            int_worse_priority = None
        dict_summary[str_level][str_variant] = {
            'execucoes': len(list_common_ids), 'otimos': int_optimal, 'no_limite': int_hit_limit,
            'segundos': shifted_geometric_mean(list_seconds), 'razao_tempo': math.exp(float_log_ratio
                                                                                     / len(list_time_ratios)),
            'nos': float_nodes, 'melhor_solucao': int_best, 'pior_em_prioridade': int_worse_priority,
            'gap_primal_medio': float_mean_gap}
        list_summary_rows.append([str_level, str_variant, len(list_common_ids), int_optimal, int_hit_limit,
                                  dict_summary[str_level][str_variant]['segundos'],
                                  dict_summary[str_level][str_variant]['razao_tempo'], float_nodes, int_best,
                                  int_worse_priority, float_mean_gap])
list_summary_columns = ['nivel', 'variante', 'execucoes', 'otimos', 'no_limite', 'segundos_media_geometrica',
                        'razao_tempo', 'nos_media_geometrica', 'melhor_solucao', 'pior_em_prioridade',
                        'gap_primal_medio']
write_table(os.path.join(str_comparison_directory, 'resumo_variantes.csv'), list_summary_columns, list_summary_rows)
write_table(os.path.join(CHART_DIRECTORY, 'resumo_variantes.csv'), list_summary_columns, list_summary_rows)

list_table_lines = ['\\begin{tabular}{@{}lrrrrrr@{}}', '\\toprule',
                    ' & \\multicolumn{4}{c}{Nível semanal} & \\multicolumn{2}{c}{Nível operacional} \\\\',
                    '\\cmidrule(lr){2-5}\\cmidrule(l){6-7}',
                    'Técnica & Ótimos & Tempo (s) & Melhor & Gap (\\%) & Ótimos & Tempo (s) \\\\',
                    '\\midrule']
for str_variant in list_compared_variants:
    dict_weekly = dict_summary['semanal'][str_variant]
    dict_daily = dict_summary['diario'][str_variant]
    str_gap = '--'
    if dict_weekly['gap_primal_medio'] is not None:
        str_gap = format_decimal(100.0 * dict_weekly['gap_primal_medio'], 2)
    list_table_lines.append(f"{TECHNIQUE_LABELS[str_variant]} & {dict_weekly['otimos']} & "
                            f"{format_decimal(dict_weekly['segundos'], 1)} & {dict_weekly['melhor_solucao']} & "
                            f"{str_gap} & {dict_daily['otimos']} & {format_decimal(dict_daily['segundos'], 1)} \\\\")
list_table_lines.append('\\bottomrule')
list_table_lines.append('\\end{tabular}')
with open(os.path.join(CHART_DIRECTORY, 'tabela_tecnicas_desagregacao.tex'), 'w', encoding='utf-8') as file_table:
    file_table.write('\n'.join(list_table_lines) + '\n')
print(f'{len(list_common_ids)} execucoes comuns a {len(list_compared_variants)} tecnicas')

for str_level in LEVELS:
    dict_ratios = {}
    for str_variant in list_compared_variants:
        dict_ratios[str_variant] = []
    for str_id in list_common_ids:
        float_best = None
        for str_variant in list_compared_variants:
            float_seconds = read_numeric(dict_rows_by_variant_id[str_variant][str_id][f'{str_level}_segundos'])
            if float_best is None or float_seconds < float_best:
                float_best = float_seconds
        for str_variant in list_compared_variants:
            float_seconds = read_numeric(dict_rows_by_variant_id[str_variant][str_id][f'{str_level}_segundos'])
            dict_ratios[str_variant].append((float_seconds + SECONDS_SHIFT) / (float_best + SECONDS_SHIFT))
    list_thresholds = [1.0, 1.25, 1.5, 2.0, 3.0, 5.0, 10.0, 20.0, 50.0, 100.0]
    list_profile_rows = []
    for float_threshold in list_thresholds:
        list_cells = [float_threshold]
        for str_variant in list_compared_variants:
            int_within = 0
            for float_ratio in dict_ratios[str_variant]:
                if float_ratio <= float_threshold:
                    int_within += 1
            list_cells.append(int_within / len(dict_ratios[str_variant]))
        list_profile_rows.append(list_cells)
    list_profile_columns = ['tau']
    for str_variant in list_compared_variants:
        list_profile_columns.append(str_variant)
    write_table(os.path.join(CHART_DIRECTORY, f'perfil_desempenho_{str_level}.csv'), list_profile_columns,
                list_profile_rows)

print(f'graficos em {CHART_DIRECTORY}')
