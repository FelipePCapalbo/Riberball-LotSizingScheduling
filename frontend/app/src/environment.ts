export interface SolverOption {
  value: string;
  label: string;
}

export interface EnvironmentConfig {
  name: string;
  solverOptions: SolverOption[];
}

const HIGHS_OPTION: SolverOption = { value: 'HIGHS', label: 'HiGHS' };

const ENVIRONMENTS: Record<string, EnvironmentConfig> = {
  main: { name: 'main', solverOptions: [HIGHS_OPTION] },
  dev: { name: 'dev', solverOptions: [HIGHS_OPTION] },
};

export const ENVIRONMENT = ENVIRONMENTS[import.meta.env.MODE];
