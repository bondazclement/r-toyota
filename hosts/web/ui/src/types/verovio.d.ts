/** Déclarations minimales pour verovio 6.x (le paquet npm ne fournit pas de types). */

declare module "verovio/wasm" {
  export interface VerovioModule {
    cwrap: (...args: unknown[]) => unknown;
  }
  const createVerovioModule: () => Promise<VerovioModule>;
  export default createVerovioModule;
}

declare module "verovio/esm" {
  import type { VerovioModule } from "verovio/wasm";

  export class VerovioToolkit {
    constructor(module: VerovioModule);
    setOptions(options: Record<string, unknown>): void;
    loadData(data: string): boolean;
    getPageCount(): number;
    renderToSVG(page: number): string;
    destroy(): void;
  }
}
