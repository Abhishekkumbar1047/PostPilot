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

export class ApiClientError extends Error {
  public readonly status: number;
  public readonly errorCode: string;
  public readonly detail: string;
  public readonly errors?: ValidationErrorDetail[];

  constructor(
    status: number,
    errorCode: string,
    detail: string,
    errors?: ValidationErrorDetail[],
  ) {
    super(detail);
    this.name = 'ApiClientError';
    this.status = status;
    this.errorCode = errorCode;
    this.detail = detail;
    this.errors = errors;
  }
}
