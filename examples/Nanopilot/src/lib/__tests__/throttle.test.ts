import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { StreamingThrottler } from '../throttle';

describe('StreamingThrottler', () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it('returns the same text until the commit delay expires', () => {
    const onCommit = vi.fn();
    const t = new StreamingThrottler(onCommit);
    t.push('hello');
    expect(onCommit).not.toHaveBeenCalled();
    vi.advanceTimersByTime(80);
    expect(onCommit).toHaveBeenCalledWith('hello');
  });

  it('uses 140ms delay when text exceeds 8_000 chars', () => {
    const onCommit = vi.fn();
    const t = new StreamingThrottler(onCommit);
    t.push('x'.repeat(8001));
    vi.advanceTimersByTime(80);
    expect(onCommit).not.toHaveBeenCalled();
    vi.advanceTimersByTime(60);
    expect(onCommit).toHaveBeenCalledWith('x'.repeat(8001));
  });

  it('uses 220ms delay when text exceeds 24_000 chars', () => {
    const onCommit = vi.fn();
    const t = new StreamingThrottler(onCommit);
    t.push('y'.repeat(24001));
    vi.advanceTimersByTime(140);
    expect(onCommit).not.toHaveBeenCalled();
    vi.advanceTimersByTime(80);
    expect(onCommit).toHaveBeenCalledWith('y'.repeat(24001));
  });

  it('flushes immediately when finalize() is called', () => {
    const onCommit = vi.fn();
    const t = new StreamingThrottler(onCommit);
    t.push('hello');
    t.finalize();
    expect(onCommit).toHaveBeenCalledWith('hello');
  });

  it('does not call onCommit after destroy()', () => {
    const onCommit = vi.fn();
    const t = new StreamingThrottler(onCommit);
    t.push('hello');
    t.destroy();
    vi.advanceTimersByTime(500);
    expect(onCommit).not.toHaveBeenCalled();
  });
});