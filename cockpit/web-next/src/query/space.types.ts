export interface MemoryBody {
  readonly ref: string;
  readonly content: string;
  readonly bytes: number;
  readonly size: number;
  readonly truncated: boolean;
}
