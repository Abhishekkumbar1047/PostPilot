export interface ValidationErrorDetail {
  loc: Array<string | number>;
  msg: string;
  type: string;
}

export interface ApiErrorEnvelope {
  detail: string;
  error_code: string;
  errors?: ValidationErrorDetail[];
}

export interface ApiClientErrorOptions {
  errors?: ValidationErrorDetail[];
  fieldErrors?: Record<string, string>;
  isAborted?: boolean;
}

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly errorCode: string;
  public readonly detail: string;
  public readonly errors?: ValidationErrorDetail[];
  public readonly fieldErrors?: Record<string, string>;
  public readonly isAborted: boolean;

  constructor(
    status: number,
    errorCode: string,
    detail: string,
    optionsOrErrors?: ApiClientErrorOptions | ValidationErrorDetail[],
  ) {
    super(detail);
    this.name = 'ApiClientError';
    this.status = status;
    this.errorCode = errorCode;
    this.detail = detail;

    if (Array.isArray(optionsOrErrors)) {
      this.errors = optionsOrErrors;
      this.isAborted = false;
    } else {
      this.errors = optionsOrErrors?.errors;
      this.fieldErrors = optionsOrErrors?.fieldErrors;
      this.isAborted = Boolean(optionsOrErrors?.isAborted);
    }
  }
}
