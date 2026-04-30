import axios, { AxiosError } from 'axios';

/**
 * Type guard for HTTP 404 errors. Centralizes axios error shape knowledge
 * so callers don't depend on raw AxiosError internals.
 */
export function isNotFoundError(error: unknown): error is AxiosError {
  return axios.isAxiosError(error) && error.response?.status === 404;
}
