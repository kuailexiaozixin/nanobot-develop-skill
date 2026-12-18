function streamingCommitDelay(length: number): number {
  if (length > 24_000) return 220;
  if (length > 8_000) return 140;
  return 80;
}

export class StreamingThrottler {
  private accumulator = '';
  private timer: ReturnType<typeof setTimeout> | null = null;
  private destroyed = false;

  constructor(private onCommit: (text: string) => void) {}

  push(text: string): void {
    if (this.destroyed) return;
    this.accumulator = text;
    if (this.timer !== null) return;
    this.timer = setTimeout(() => this._flush(), streamingCommitDelay(this.accumulator.length));
  }

  finalize(): void {
    if (this.destroyed) return;
    this._flush();
  }

  destroy(): void {
    this.destroyed = true;
    if (this.timer !== null) {
      clearTimeout(this.timer);
      this.timer = null;
    }
  }

  private _flush(): void {
    if (this.timer !== null) {
      clearTimeout(this.timer);
      this.timer = null;
    }
    this.onCommit(this.accumulator);
  }
}