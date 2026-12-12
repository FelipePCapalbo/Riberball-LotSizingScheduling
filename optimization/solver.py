import os
import tempfile
import time

import highspy
import numpy
import pulp
from ortools.linear_solver.python import model_builder


def solve_lexicographic(problem, list_stage_expressions, str_solver_name, int_time_limit, int_threads, int_seed,
                        str_log_file, float_heuristic_seconds):
    list_stage_values = []
    list_stage_reports = []
    bool_heuristic = float_heuristic_seconds is not None
    float_spent_on_heuristic = 0.0
    if bool_heuristic:
        float_spent_on_heuristic = float_heuristic_seconds
    float_started_at = time.perf_counter() - float_spent_on_heuristic
    list_heuristic_objective = None
    bool_heuristic_feasible = None
    bool_heuristic_used = None
    str_status = 'Optimal'
    bool_hit_time_limit = False
    bool_continue = True
    int_stage = 0
    while int_stage < len(list_stage_expressions) and bool_continue:
        float_stage_started_at = time.perf_counter()
        if int_stage == 0:
            float_stage_started_at = float_started_at
        if int_stage == 0 and bool_heuristic:
            list_heuristic_objective = []
            for expression_stage in list_stage_expressions:
                list_heuristic_objective.append(pulp.value(expression_stage))
            bool_heuristic_feasible = problem.valid(1e-6)
        float_remaining = int_time_limit - (time.perf_counter() - float_started_at)
        if int_stage == 0:
            float_stage_budget = ((float_remaining + float_spent_on_heuristic) / len(list_stage_expressions)
                                  - float_spent_on_heuristic)
        else:
            float_stage_budget = float_remaining / (len(list_stage_expressions) - int_stage)
        int_stage_time_limit = int(float_stage_budget)
        if int_stage_time_limit < 1:
            int_stage_time_limit = 1
        problem.setObjective(list_stage_expressions[int_stage])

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
                bool_read_start_log = int_stage == 0 and bool_heuristic
                if bool_read_start_log:
                    if str_log_file:
                        str_start_log = str_log_file
                        int_log_offset = os.path.getsize(str_log_file)
                    else:
                        str_start_log = os.path.join(str_directory, 'highs.log')
                        int_log_offset = 0
                    highs_model.setOptionValue('log_to_console', False)
                    highs_model.setOptionValue('log_file', str_start_log)
                elif str_log_file:
                    highs_model.setOptionValue('log_to_console', False)
                    highs_model.setOptionValue('log_file', str_log_file)
                else:
                    highs_model.setOptionValue('output_flag', False)
                highs_model.readModel(str_mps_path)
                highs_model.setOptionValue('time_limit', float(int_stage_time_limit))
                highs_model.setOptionValue('random_seed', int_seed)
                if int_threads:
                    highs_model.setOptionValue('threads', int_threads)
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
                if bool_read_start_log:
                    highs_model.setOptionValue('log_file', '')
                    bool_heuristic_used = False
                    with open(str_start_log, encoding='utf-8', errors='replace') as file_log:
                        file_log.seek(int_log_offset)
                        for str_log_line in file_log:
                            if str_log_line.startswith('Assessing feasibility of MIP solution'):
                                if str_log_line.rstrip().endswith(': feasible'):
                                    bool_heuristic_used = True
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
                    str_stage_status = 'Optimal'
                elif bool_has_solution:
                    str_stage_status = 'Feasible'
                elif highs_status == highspy.HighsModelStatus.kInfeasible:
                    str_stage_status = 'Infeasible'
                else:
                    str_stage_status = 'Not Solved'
                bool_stage_hit_time_limit = highs_status == highspy.HighsModelStatus.kTimeLimit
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
                ortools_solver.set_time_limit_in_seconds(int_stage_time_limit)
                ortools_status = ortools_solver.solve(ortools_model)
                if ortools_status in (model_builder.SolveStatus.OPTIMAL, model_builder.SolveStatus.FEASIBLE):
                    for int_index in range(ortools_model.num_variables):
                        ortools_variable = ortools_model.var_from_index(int_index)
                        dict_values[ortools_variable.name] = ortools_solver.value(ortools_variable)
                    float_objective = ortools_solver.objective_value
                    float_bound = ortools_solver.best_objective_bound
                if ortools_status == model_builder.SolveStatus.OPTIMAL:
                    str_stage_status = 'Optimal'
                elif ortools_status == model_builder.SolveStatus.FEASIBLE:
                    str_stage_status = 'Feasible'
                elif ortools_status == model_builder.SolveStatus.INFEASIBLE:
                    str_stage_status = 'Infeasible'
                else:
                    str_stage_status = 'Not Solved'
                bool_stage_hit_time_limit = ortools_status in (model_builder.SolveStatus.FEASIBLE,
                                                               model_builder.SolveStatus.NOT_SOLVED)
                dict_effort['variables'] = ortools_model.num_variables
                dict_effort['constraints'] = ortools_model.num_constraints

        problem.assignVarsVals(dict_values)
        if bool_stage_hit_time_limit:
            bool_hit_time_limit = True

        if float_objective is None:
            float_gap = None
        elif abs(float_objective) > 1.0:
            float_gap = (float_objective - float_bound) / abs(float_objective)
        else:
            float_gap = float_objective - float_bound
        list_stage_reports.append({
            'stage': int_stage + 1,
            'status': str_stage_status,
            'objective': float_objective,
            'bound': float_bound,
            'gap': float_gap,
            'hit_time_limit': bool_stage_hit_time_limit,
            'seconds': time.perf_counter() - float_stage_started_at,
            'nodes': dict_effort['nodes'],
            'simplex_iterations': dict_effort['simplex_iterations'],
            'variables': dict_effort['variables'],
            'binaries': dict_effort['binaries'],
            'integers': dict_effort['integers'],
            'constraints': dict_effort['constraints'],
            'nonzeros': dict_effort['nonzeros'],
        })
        if int_stage == 0:
            list_stage_reports[0]['heuristic_seconds'] = float_heuristic_seconds
            list_stage_reports[0]['heuristic_objective'] = list_heuristic_objective
            list_stage_reports[0]['heuristic_feasible'] = bool_heuristic_feasible
            list_stage_reports[0]['heuristic_used'] = bool_heuristic_used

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
