import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate, Outlet } from "react-router-dom";

import { ApiError, auth } from "../api/client";
import { useAuthStore } from "../store/auth";

export function RequireAuth() {
  const setEmail = useAuthStore((state) => state.setEmail);
  const { data, error, isPending } = useQuery({ queryKey: ["me"], queryFn: auth.me });

  useEffect(() => {
    if (data) setEmail(data.email);
  }, [data, setEmail]);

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
