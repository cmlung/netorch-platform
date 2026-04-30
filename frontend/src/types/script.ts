import { User } from './user';

export interface Script {
  id: string;
  name: string;
  description?: string;
  script_type: 'python' | 'ansible' | 'ios_command';
  content: string;
  file_extension: string;
  tags: string[];
  is_public: boolean;
  created_by: string;
  created_at: string;
  updated_at: string;
  version: number;
  creator?: User;
  updater?: User;
}

export interface CreateScriptRequest {
  name: string;
  description?: string;
  script_type: 'python' | 'ansible' | 'ios_command';
  content: string;
  file_extension: string;
  tags?: string[];
  is_public?: boolean;
}

export interface UpdateScriptRequest {
  name?: string;
  description?: string;
  content?: string;
  tags?: string[];
  is_public?: boolean;
  change_message?: string;
  expected_version: number;
}

export interface ScriptVersion {
  id: string;
  script_id: string;
  version_number: number;
  content: string;
  change_message?: string;
  created_by?: string;
  created_at: string;
  creator?: User;
}

export interface ScriptListResponse {
  success: boolean;
  data: Script[];
  pagination: {
    page: number;
    page_size: number;
    total: number;
    total_pages: number;
  };
}

export interface ScriptVersionConflictError {
  success: false;
  error: {
    code: 'VERSION_CONFLICT';
    message: string;
    details: ScriptConflictDetails;
    request_id?: string;
  };
}

export interface ScriptConflictDetails {
  current_version: number;
  current_data: Script;
}

export class ScriptConflictError extends Error {
  details: ScriptConflictDetails;

  constructor(details: ScriptConflictDetails, message = 'Script version conflict') {
    super(message);
    this.name = 'ScriptConflictError';
    this.details = details;
  }
}
