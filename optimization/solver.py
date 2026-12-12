import os
import tempfile
import time

import highspy
import numpy
import pulp
from ortools.linear_solver.python import model_builder


def solve_stage(problem, str_solver_name, float_time_limit, float_absolute_gap, int_threads, int_seed,
                str_log_file):
    float_started_at = time.perf_counter()
    dict_start = {}
    for variable in problem.variables():
        if variable.varValue is not None:
            dict_start[variable.name] = variable.varValue

    with tempfile.TemporaryDirectory() as str_directory:
        str_mps_path = os.path.join(str_directory, 'problem.mps')
        problem.writeMPS(str_mps_path)
        dict_values = {}
        float_objective = None
        float_bound = None
        dict_effort = {'nodes': None, 'simplex_iterations': None, 'variables': None,
                       'binaries': None, 'integers': None, 'constraints': None, 'nonzeros': None}

        if str_solver_name.upper() == 'HIGHS':
            highs_model = highspy.Highs()
            highspy.Highs.resetGlobalScheduler(True)
            if str_log_file:
                highs_model.setOptionValue('log_to_console', False)
                highs_model.setOptionValue('log_file', str_log_file)
            else:
                highs_model.setOptionValue('output_flag', False)
            highs_model.readModel(str_mps_path)
            highs_model.setOptionValue('time_limit', float(float_time_limit))
            highs_model.setOptionValue('random_seed', int_seed)
            if int_threads:
                highs_model.setOptionValue('threads', int_threads)
            if float_absolute_gap is not None:
                highs_model.setOptionValue('mip_abs_gap', float_absolute_gap)
            highs_lp = highs_model.getLp()
            list_column_names = highs_lp.col_names_
            if len(dict_start) > 0:
                list_start_indices = []
                list_start_values = []
                for int_index in range(len(list_column_names)):
                    if list_column_names[int_index] in dict_start:
                        list_start_indices.append(int_index)
                        list_start_values.append(dict_start[list_column_names[int_index]])
                highs_model.setSolution(len(list_start_indices), numpy.array(list_start_indices, dtype=numpy.int32),
                                        numpy.array(list_start_values, dtype=numpy.float64))
            highs_model.run()
            highs_status = highs_model.getModelStatus()
            highs_info = highs_model.getInfo()
            bool_has_solution = highs_info.primal_solution_status == highspy.SolutionStatus.kSolutionStatusFeasible
            int_binaries = 0
            int_general_integers = 0
            list_integrality = highs_lp.integrality_
            list_column_lower = highs_lp.col_lower_
            list_column_upper = highs_lp.col_upper_
            for int_index in range(len(list_integrality)):
                if list_integrality[int_index] == highspy.HighsVarType.kInteger:
                    if list_column_lower[int_index] == 0 and list_column_upper[int_index] == 1:
                        int_binaries += 1
                    else:
                        int_general_integers += 1
            if bool_has_solution:
                list_column_values = highs_model.getSolution().col_value
                for int_index in range(len(list_column_names)):
                    dict_values[list_column_names[int_index]] = list_column_values[int_index]
                float_objective = highs_info.objective_function_value
                if int_binaries + int_general_integers > 0:
                    float_bound = highs_info.mip_dual_bound
                else:
                    float_bound = highs_info.objective_function_value
            if highs_status == highspy.HighsModelStatus.kOptimal:
                str_status = 'Optimal'
            elif bool_has_solution:
                str_status = 'Feasible'
            elif highs_status == highspy.HighsModelStatus.kInfeasible:
                str_status = 'Infeasible'
            else:
                str_status = 'Not Solved'
            bool_hit_time_limit = highs_status == highspy.HighsModelStatus.kTimeLimit
            dict_effort['nodes'] = highs_info.mip_node_count
            dict_effort['simplex_iterations'] = highs_info.simplex_iteration_count
            dict_effort['variables'] = highs_lp.num_col_
            dict_effort['binaries'] = int_binaries
            dict_effort['integers'] = int_binaries + int_general_integers
            dict_effort['constraints'] = highs_lp.num_row_
            dict_effort['nonzeros'] = len(highs_lp.a_matrix_.value_)

        else:
            ortools_model = model_builder.Model()
            ortools_model.import_from_mps_file(str_mps_path)
            for int_index in range(ortools_model.num_variables):
                ortools_variable = ortools_model.var_from_index(int_index)
                if ortools_variable.name in dict_start:
                    ortools_model.add_hint(ortools_variable, dict_start[ortools_variable.name])
            ortools_solver = model_builder.Solver('scip')
            ortools_solver.set_time_limit_in_seconds(float_time_limit)
            if float_absolute_gap is not None:
                ortools_solver.set_solver_specific_parameters(f'limits/absgap = {float_absolute_gap}')
            ortools_status = ortools_solver.solve(ortools_model)
            if ortools_status in (model_builder.SolveStatus.OPTIMAL, model_builder.SolveStatus.FEASIBLE):
                for int_index in range(ortools_model.num_variables):
                    ortools_variable = ortools_model.var_from_index(int_index)
                    dict_values[ortools_variable.name] = ortools_solver.value(ortools_variable)
                float_objective = ortools_solver.objective_value
                float_bound = ortools_solver.best_objective_bound
            if ortools_status == model_builder.SolveStatus.OPTIMAL:
                str_status = 'Optimal'
            elif ortools_status == model_builder.SolveStatus.FEASIBLE:
                str_status = 'Feasible'
            elif ortools_status == model_builder.SolveStatus.INFEASIBLE:
                str_status = 'Infeasible'
            else:
                str_status = 'Not Solved'
            bool_hit_time_limit = ortools_status in (model_builder.SolveStatus.FEASIBLE,
                                                     model_builder.SolveStatus.NOT_SOLVED)
            dict_effort['variables'] = ortools_model.num_variables
            dict_effort['constraints'] = ortools_model.num_constraints

    problem.assignVarsVals(dict_values)

    if float_objective is None:
        float_gap = None
    elif abs(float_objective) > 1.0:
        float_gap = (float_objective - float_bound) / abs(float_objective)
    else:
        float_gap = float_objective - float_bound
    return {
        'status': str_status,
        'objective': float_objective,
        'bound': float_bound,
        'gap': float_gap,
        'hit_time_limit': bool_hit_time_limit,
        'seconds': time.perf_counter() - float_started_at,
        'nodes': dict_effort['nodes'],
        'simplex_iterations': dict_effort['simplex_iterations'],
        'variables': dict_effort['variables'],
        'binaries': dict_effort['binaries'],
        'integers': dict_effort['integers'],
        'constraints': dict_effort['constraints'],
        'nonzeros': dict_effort['nonzeros'],
    }


def solve_lexicographic(problem, list_stage_expressions, list_stage_segments, str_solver_name, int_time_limit,
                        int_threads, int_seed, str_log_file, float_cascade_time_share, float_tie_breaker_weight):
    list_stage_values = []
    list_stage_reports = []
    float_started_at = time.perf_counter()
    str_status = 'Optimal'
    bool_hit_time_limit = False
    bool_continue = True
    int_stage = 0
    while int_stage < len(list_stage_expressions) and bool_continue:
        float_stage_started_at = time.perf_counter()
        float_remaining = int_time_limit - (float_stage_started_at - float_started_at)
        int_stage_time_limit = int(float_remaining / (len(list_stage_expressions) - int_stage))
        if int_stage_time_limit < 1:
            int_stage_time_limit = 1

        list_segments = list_stage_segments[int_stage]
        list_segment_reports = []
        float_cascade_seconds = 0.0
        if len(list_segments) > 1:
            float_cascade_budget = float_cascade_time_share * int_stage_time_limit
            list_segment_locks = []
            int_segment = 0
            while int_segment < len(list_segments):
                float_cascade_seconds = time.perf_counter() - float_stage_started_at
                float_segment_time_limit = ((float_cascade_budget - float_cascade_seconds)
                                            / (len(list_segments) - int_segment))
                float_current_value = pulp.value(list_segments[int_segment])
                if float_current_value is not None and float_current_value < 1e-6:
                    str_skip_status = 'Zero'
                elif float_segment_time_limit < 1.0:
                    str_skip_status = 'No Time'
                else:
                    str_skip_status = None

                if str_skip_status is None:
                    float_cost_reference = pulp.value(list_stage_expressions[-1])
                    if float_cost_reference is None:
                        problem.setObjective(list_segments[int_segment])
                        float_absolute_gap = None
                    else:
                        problem.setObjective(list_segments[int_segment]
                                             + float_tie_breaker_weight * list_stage_expressions[-1])
                        float_absolute_gap = 1.0 + float_tie_breaker_weight * abs(float_cost_reference)
                    dict_segment_report = solve_stage(problem, str_solver_name, float_segment_time_limit,
                                                      float_absolute_gap, int_threads, int_seed, str_log_file)
                else:
                    dict_segment_report = {'status': str_skip_status, 'objective': None, 'bound': None, 'gap': None,
                                           'hit_time_limit': False, 'seconds': 0.0, 'nodes': None,
                                           'simplex_iterations': None, 'variables': None, 'binaries': None,
                                           'integers': None, 'constraints': None, 'nonzeros': None}
                dict_segment_report['segment'] = int_segment + 1
                dict_segment_report['segment_value'] = None
                if dict_segment_report['status'] in ('Optimal', 'Feasible', 'Zero'):
                    float_segment_value = pulp.value(list_segments[int_segment])
                    dict_segment_report['segment_value'] = float_segment_value
                    str_lock_name = f'trava_{int_stage + 1}_segmento_{int_segment + 1}'
                    problem += (list_segments[int_segment]
                                <= float_segment_value + abs(float_segment_value) * 1e-5 + 1.0, str_lock_name)
                    list_segment_locks.append(str_lock_name)
                list_segment_reports.append(dict_segment_report)
                int_segment += 1
            for str_lock_name in list_segment_locks:
                del problem.constraints[str_lock_name]
            float_cascade_seconds = time.perf_counter() - float_stage_started_at

        float_exact_time_limit = int_stage_time_limit - float_cascade_seconds
        if float_exact_time_limit < (1.0 - float_cascade_time_share) * int_stage_time_limit:
            float_exact_time_limit = (1.0 - float_cascade_time_share) * int_stage_time_limit
        if float_exact_time_limit < 1.0:
            float_exact_time_limit = 1.0
        problem.setObjective(list_stage_expressions[int_stage])
        dict_exact_report = solve_stage(problem, str_solver_name, float_exact_time_limit, None, int_threads,
                                        int_seed, str_log_file)
        str_stage_status = dict_exact_report['status']
        if dict_exact_report['hit_time_limit']:
            bool_hit_time_limit = True

        float_nodes = dict_exact_report['nodes']
        float_simplex_iterations = dict_exact_report['simplex_iterations']
        for dict_segment_report in list_segment_reports:
            if dict_segment_report['nodes'] is not None and float_nodes is not None:
                float_nodes += dict_segment_report['nodes']
                float_simplex_iterations += dict_segment_report['simplex_iterations']
        list_stage_reports.append({
            'stage': int_stage + 1,
            'status': str_stage_status,
            'objective': dict_exact_report['objective'],
            'bound': dict_exact_report['bound'],
            'gap': dict_exact_report['gap'],
            'hit_time_limit': dict_exact_report['hit_time_limit'],
            'seconds': time.perf_counter() - float_stage_started_at,
            'nodes': float_nodes,
            'simplex_iterations': float_simplex_iterations,
            'variables': dict_exact_report['variables'],
            'binaries': dict_exact_report['binaries'],
            'integers': dict_exact_report['integers'],
            'constraints': dict_exact_report['constraints'],
            'nonzeros': dict_exact_report['nonzeros'],
            'segments': list_segment_reports,
        })

        if str_stage_status in ('Optimal', 'Feasible'):
            float_stage_value = pulp.value(list_stage_expressions[int_stage])
            list_stage_values.append(float_stage_value)
            problem += (list_stage_expressions[int_stage] <= float_stage_value, f'trava_{int_stage + 1}')
            if str_stage_status == 'Feasible':
                str_status = 'Feasible'
        else:
            bool_continue = False
            if len(list_stage_values) == 0:
                str_status = str_stage_status
            else:
                str_status = 'Feasible'
        int_stage += 1
    return str_status, bool_hit_time_limit, list_stage_values, list_stage_reports
