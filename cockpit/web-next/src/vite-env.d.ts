/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_APP_CHANNEL?: string;
  readonly VITE_APP_ORIGIN?: string;
  readonly VITE_LEGACY_ORIGIN?: string;
  readonly VITE_API_BASE?: string;
  readonly VITE_BUILD_REVISION?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
