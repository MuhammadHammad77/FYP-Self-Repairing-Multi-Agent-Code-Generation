// Module M4 – Web interface: login state – owner: Muhammad Hammad – implements FR-UI-01 (UC-01)
import { createContext, useContext, useEffect, useState } from "react";
import { Navigate, Outlet, useLocation, useOutletContext } from "react-router-dom";
import { api, setSessionEndHandler, token } from "./api.js";
import { Alert, Loading } from "./components/ui.jsx";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(Boolean(token.get()));
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState("");

  const forget = (message = "") => {
    token.clear();
    setUser(null);
    setNotice(message);
  };

  const checkSession = () => {
    setChecking(true);
    setError(null);
    api("GET", "/auth/me")
      .then(setUser)
      .catch((e) => e.status !== 401 && setError(e))
      .finally(() => setChecking(false));
  };

  useEffect(() => {
    setSessionEndHandler(() => forget("Your session has ended. Please log in again."));
    if (token.get()) checkSession();
  }, []);

  const login = async (email, password) => {
    const result = await api("POST", "/auth/login", { email, password });
    token.set(result.access_token);
    setNotice("");
    setUser(result.user);
  };
  const register = async (name, email, password) => {
    await api("POST", "/auth/register", { name, email, password });
    await login(email, password);
  };
  const logout = async () => {
    await api("POST", "/auth/logout").catch(() => {}); // the token is forgotten in any case
    forget();
  };

  if (checking) return <Loading text="Checking your session..." />;
  if (error)
    return (
      <div className="mx-auto max-w-lg p-8">
        <Alert error={error} onRetry={checkSession} />
      </div>
    );
  return <AuthContext.Provider value={{ user, notice, login, register, logout }}>{children}</AuthContext.Provider>;
}

export function RequireLogin() {
  const { user } = useAuth();
  const location = useLocation();
  const context = useOutletContext(); // pass the data of the page frame on to the pages
  return user ? <Outlet context={context} /> : <Navigate to="/login" replace state={{ from: location.pathname }} />;
}

export function OnlyLoggedOut() {
  const { user } = useAuth();
  const location = useLocation();
  return user ? <Navigate to={location.state?.from || "/"} replace /> : <Outlet />;
}
