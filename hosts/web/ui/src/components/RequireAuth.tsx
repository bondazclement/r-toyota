import { useQuery } from "@tanstack/react-query";
import { Navigate, Outlet } from "react-router-dom";

import { ApiError, auth } from "../api/client";

export function RequireAuth() {
  const { error, isPending } = useQuery({ queryKey: ["me"], queryFn: auth.me });

  if (isPending) {
    return <p className="p-8 text-neutral-500">Chargement…</p>;
  }
  if (error instanceof ApiError && error.status === 401) {
    return <Navigate to="/login" replace />;
  }
  if (error) {
    return <p className="p-8 text-red-600">Erreur : {error.message}</p>;
  }
  return <Outlet />;
}
