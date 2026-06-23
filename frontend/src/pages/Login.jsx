import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { Button } from "../components/ui/button";
import { Input } from "../components/ui/input";
import { Label } from "../components/ui/label";
import { toast } from "sonner";

export default function Login() {
  const { login, signup } = useAuth();
  const nav = useNavigate();
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      if (mode === "login") await login(email, password);
      else await signup(email, password, name);
      toast.success(mode === "login" ? "Welcome back" : "Account created. Loading your inbox…");
      nav("/");
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Authentication failed");
    } finally { setLoading(false); }
  };

  return (
    <div className="min-h-screen flex bg-white">
      {/* Left brand */}
      <div className="hidden lg:flex w-1/2 bg-black text-white p-12 flex-col justify-between">
        <div>
          <div className="font-heading text-2xl font-bold tracking-tight">LUMEN<span className="ikb">/</span>MAIL</div>
          <div className="mt-2 text-xs tracking-wider-xs uppercase text-zinc-400">AI command center for your inbox</div>
        </div>
        <div className="space-y-6">
          <h1 className="font-heading text-4xl sm:text-5xl font-bold leading-[1.05]">
            Email,<br/>made <span className="ikb">intelligent</span>.
          </h1>
          <ul className="text-sm space-y-2 text-zinc-300 font-body">
            <li>— Read messages aloud, dictate replies with voice.</li>
            <li>— Auto-triage with sentiment & urgency flags.</li>
            <li>— Summarize threads, query your inbox with RAG.</li>
            <li>— Extract meetings, surface invoices, run financial analysis.</li>
          </ul>
        </div>
        <div className="text-xs text-zinc-500 font-mono-data">v1.0 · powered by Claude Sonnet 4.6</div>
      </div>

      {/* Right form */}
      <div className="flex-1 flex items-center justify-center p-6">
        <form onSubmit={submit} className="w-full max-w-sm space-y-5" data-testid="auth-form">
          <div>
            <div className="text-xs tracking-wider-xs uppercase text-zinc-500">{mode === "login" ? "Sign in" : "Create account"}</div>
            <h2 className="font-heading text-3xl font-bold mt-1">{mode === "login" ? "Welcome back" : "Get started"}</h2>
          </div>
          {mode === "signup" && (
            <div className="space-y-1.5">
              <Label htmlFor="name">Full name</Label>
              <Input id="name" data-testid="signup-name" value={name} onChange={(e) => setName(e.target.value)} required className="rounded-none" />
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="email">Email</Label>
            <Input id="email" type="email" data-testid="auth-email" value={email} onChange={(e) => setEmail(e.target.value)} required className="rounded-none" />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="pw">Password</Label>
            <Input id="pw" type="password" data-testid="auth-password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={6} className="rounded-none" />
          </div>
          <Button data-testid="auth-submit" type="submit" disabled={loading} className="w-full rounded-none bg-black hover:bg-zinc-800 text-white font-medium">
            {loading ? "…" : mode === "login" ? "Sign in" : "Create account"}
          </Button>
          <button
            type="button"
            onClick={() => setMode(mode === "login" ? "signup" : "login")}
            data-testid="auth-toggle"
            className="block w-full text-center text-xs text-zinc-600 hover:text-black"
          >
            {mode === "login" ? "Don't have an account? Sign up" : "Already have an account? Sign in"}
          </button>
          <Link to="/" className="hidden" />
        </form>
      </div>
    </div>
  );
}
