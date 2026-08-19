import React, { useState } from 'react';

const API = "";

export default function AuthScreen({ theme, THEMES, setToken }) {
  const t = THEMES[theme] || THEMES.dark;
  const [isLogin, setIsLogin] = useState(true);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      if (isLogin) {
        const formData = new URLSearchParams();
        formData.append("username", email);
        formData.append("password", password);

        const res = await fetch(`${API}/api/auth/token`, {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded" },
          body: formData
        });

        if (!res.ok) throw new Error("Invalid credentials");
        const data = await res.json();
        localStorage.setItem("token", data.access_token);
        setToken(data.access_token);
      } else {
        const res = await fetch(`${API}/api/auth/register`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email, password, full_name: fullName })
        });
        if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || "Registration failed");
        }
        
        // After register, auto-login
        const formData = new URLSearchParams();
        formData.append("username", email);
        formData.append("password", password);
        const tokenRes = await fetch(`${API}/api/auth/token`, {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded" },
          body: formData
        });
        const data = await tokenRes.json();
        localStorage.setItem("token", data.access_token);
        setToken(data.access_token);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      display: "flex", alignItems: "center", justifyContent: "center",
      width: "100%", height: "100%", position: "relative", zIndex: 10
    }}>
      <div style={{
        background: t.surface,
        border: `1px solid ${t.border}`,
        borderRadius: 24,
        padding: "40px 40px",
        width: 400,
        boxShadow: t.shadow,
        backdropFilter: "blur(20px)"
      }}>
        <div style={{ textAlign: "center", marginBottom: 30 }}>
          <div style={{
            fontSize: 28, fontWeight: 700, fontFamily: "'Playfair Display',serif",
            color: t.text, marginBottom: 8
          }}>Study AI 2.0</div>
          <div style={{ color: t.muted, fontSize: 14 }}>Intelligent Study Companion</div>
        </div>

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          {!isLogin && (
            <input
              type="text" placeholder="Full Name" required
              value={fullName} onChange={e => setFullName(e.target.value)}
              style={{
                background: t.elevated, border: `1px solid ${t.border}`, borderRadius: 12,
                padding: "14px 16px", color: t.text, fontSize: 14, outline: "none", width: "100%"
              }}
            />
          )}
          
          <input
            type="email" placeholder="Email address" required
            value={email} onChange={e => setEmail(e.target.value)}
            style={{
              background: t.elevated, border: `1px solid ${t.border}`, borderRadius: 12,
              padding: "14px 16px", color: t.text, fontSize: 14, outline: "none", width: "100%"
            }}
          />
          
          <input
            type="password" placeholder="Password" required
            value={password} onChange={e => setPassword(e.target.value)}
            style={{
              background: t.elevated, border: `1px solid ${t.border}`, borderRadius: 12,
              padding: "14px 16px", color: t.text, fontSize: 14, outline: "none", width: "100%"
            }}
          />

          {error && <div style={{ color: t.danger, fontSize: 13, textAlign: "center" }}>{error}</div>}

          <button
            type="submit" disabled={loading}
            style={{
              background: t.acc, color: t.bg, border: "none", borderRadius: 12,
              padding: "14px", fontSize: 15, fontWeight: 600, cursor: loading ? "wait" : "pointer",
              marginTop: 8, transition: "opacity 0.2s"
            }}
          >
            {loading ? "Authenticating..." : (isLogin ? "Sign In" : "Create Account")}
          </button>
        </form>

        <div style={{ textAlign: "center", marginTop: 24, fontSize: 13, color: t.muted }}>
          {isLogin ? "Don't have an account? " : "Already have an account? "}
          <span
            onClick={() => { setIsLogin(!isLogin); setError(''); }}
            style={{ color: t.acc, cursor: "pointer", fontWeight: 600 }}
          >
            {isLogin ? "Sign up" : "Log in"}
          </span>
        </div>
      </div>
    </div>
  );
}
