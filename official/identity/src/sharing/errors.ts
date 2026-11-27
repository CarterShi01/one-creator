export class SharingError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = "SharingError";
  }
}

export function sharingStorageError(): SharingError {
  return new SharingError(
    503, "sharing_storage_unavailable", "Sharing storage is unavailable or failed authentication.",
  );
}
