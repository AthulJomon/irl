import { createContext, useContext, type ReactNode } from 'react';
import type { IrlApi } from '@/api/client';
import { getApi } from '@/api';

const ApiContext = createContext<IrlApi | null>(null);

export function ApiProvider({ api, children }: { api?: IrlApi; children: ReactNode }) {
  return <ApiContext.Provider value={api ?? getApi()}>{children}</ApiContext.Provider>;
}

export function useApi(): IrlApi {
  const api = useContext(ApiContext);
  return api ?? getApi();
}
