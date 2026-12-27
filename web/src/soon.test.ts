import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { soon } from "./soon";

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

const never = new Promise<string>(() => {});

test("un dibujo que no termina se da por perdido, y uno que termina llega", async () => {
  await expect(soon(Promise.resolve("listo"), () => false)).resolves.toBe("listo");
  await expect(soon(Promise.reject(new Error("roto")), () => false)).rejects.toThrow("roto");
  const lost = expect(soon(never, () => false)).rejects.toThrow("too slow");
  await vi.advanceTimersByTimeAsync(20_000);
  await lost;
  expect(vi.getTimerCount()).toBe(0);
});

test("con la pestaña escondida el tiempo no corre", async () => {
  let away = true;
  const failed = vi.fn();
  soon(never, () => away).catch(failed);
  await vi.advanceTimersByTimeAsync(600_000);
  expect(failed).not.toHaveBeenCalled();
  away = false;
  await vi.advanceTimersByTimeAsync(20_000);
  expect(failed).toHaveBeenCalledOnce();
});
