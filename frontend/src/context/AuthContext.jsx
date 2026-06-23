import { createContext, useContext, useEffect, useState, useCallback } from "react";
import { api } from "../lib/api";

const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try { return JSON.parse(localStorage.getItem("lumen_user") || "null"); } catch { return null; }
  });
  const [booting, setBooting] = useState(true);

  useEffect(() => {
    const t = localStorage.getItem("lumen_token");
    if (!t) { setBooting(false); return; }
    api.get("/auth/me").then((r) => {
      setUser(r.data);
      localStorage.setItem("lumen_user", JSON.stringify(r.data));
    }).catch(() => {
      localStorage.removeItem("lumen_token");
      localStorage.removeItem("lumen_user");
      setUser(null);
    }).finally(() => setBooting(false));
  }, []);

  const login = useCallback(async (email, password) => {
    const r = await api.post("/auth/login", { email, password });
    localStorage.setItem("lumen_token", r.data.token);
    localStorage.setItem("lumen_user", JSON.stringify(r.data.user));
    setUser(r.data.user);
    return r.data.user;
  }, []);

  const signup = useCallback(async (email, password, name) => {
    const r = await api.post("/auth/signup", { email, password, name });
    localStorage.setItem("lumen_token", r.data.token);
    localStorage.setItem("lumen_user", JSON.stringify(r.data.user));
    setUser(r.data.user);
    return r.data.user;
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem("lumen_token");
    localStorage.removeItem("lumen_user");
    setUser(null);
  }, []);

  return (
    <AuthCtx.Provider value={{ user, booting, login, signup, logout }}>
      {children}
    </AuthCtx.Provider>
  );
}

export const useAuth = () => useContext(AuthCtx);
