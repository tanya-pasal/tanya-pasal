"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ambilPasal } from "@/lib/api";
import type { PasalResponse } from "@/lib/types";

type KeadaanEntri =
  | { keadaan: "memuat" }
  | { keadaan: "ada"; data: PasalResponse }
  | { keadaan: "gagal" };

interface NilaiKonteks {
  entri: Record<string, KeadaanEntri>;
  minta: (id: string) => void;
}

const KonteksPasal = createContext<NilaiKonteks | null>(null);

// Cache detail pasal untuk chip sitasi. Satu id hanya diambil sekali; chip
// memintanya saat muncul supaya status pasal terlihat tanpa menunggu klik.
export function PasalProvider({ children }: { children: ReactNode }) {
  const [entri, setEntri] = useState<Record<string, KeadaanEntri>>({});
  const diminta = useRef(new Set<string>());
  const pengendali = useRef<AbortController[]>([]);

  useEffect(() => {
    const daftar = pengendali.current;
    return () => {
      for (const ctrl of daftar) {
        ctrl.abort();
      }
    };
  }, []);

  const minta = useCallback((id: string) => {
    if (!id || diminta.current.has(id)) {
      return;
    }
    diminta.current.add(id);
    const ctrl = new AbortController();
    pengendali.current.push(ctrl);
    setEntri((sebelumnya) =>
      sebelumnya[id] ? sebelumnya : { ...sebelumnya, [id]: { keadaan: "memuat" } },
    );
    ambilPasal(id, ctrl.signal)
      .then((data) => {
        setEntri((sebelumnya) => ({ ...sebelumnya, [id]: { keadaan: "ada", data } }));
      })
      .catch(() => {
        if (ctrl.signal.aborted) {
          return;
        }
        diminta.current.delete(id);
        setEntri((sebelumnya) => ({ ...sebelumnya, [id]: { keadaan: "gagal" } }));
      });
  }, []);

  const nilai = useMemo(() => ({ entri, minta }), [entri, minta]);

  return <KonteksPasal.Provider value={nilai}>{children}</KonteksPasal.Provider>;
}

export function usePasalCache(): NilaiKonteks {
  const nilai = useContext(KonteksPasal);
  if (!nilai) {
    throw new Error("usePasalCache harus dipakai di dalam PasalProvider");
  }
  return nilai;
}
