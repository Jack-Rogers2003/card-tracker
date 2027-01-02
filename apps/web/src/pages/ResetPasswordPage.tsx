import { type SyntheticEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { PasswordField } from "../components/PasswordField";
import { AuthShell, FormError } from "./AuthShell";

export function ResetPasswordPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [requestNotice, setRequestNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [requesting, setRequesting] = useState(false);
  const [confirming, setConfirming] = useState(false);

  async function handleRequest(e: SyntheticEvent) {
    e.preventDefault();
    setError(null);
    setRequestNotice(null);
    setRequesting(true);
    try {
      const res = await api.requestPasswordReset(email);
      setRequestNotice(res.detail);
      if (res.reset_token) setToken(res.reset_token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not request password reset.");
    } finally {
      setRequesting(false);
    }
  }

  async function handleConfirm(e: SyntheticEvent) {
    e.preventDefault();
    setError(null);
    setConfirming(true);
    try {
      await api.confirmPasswordReset(token, newPassword);
      void navigate("/login", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset password.");
    } finally {
      setConfirming(false);
    }
  }

  return (
    <AuthShell
      title="Reset password"
      subtitle="Request a reset token and choose a new password."
      footer={
        <Link to="/login" className="font-medium text-indigo-600 hover:text-indigo-500">
          Back to log in
        </Link>
      }
    >
      <div className="space-y-6">
        <FormError message={error} />
        {requestNotice && (
          <output
            aria-live="polite"
            className="block rounded-lg bg-indigo-50 px-3 py-2 text-xs text-indigo-800"
          >
            {requestNotice}
          </output>
        )}
        <form onSubmit={(e) => void handleRequest(e)} className="space-y-4">
          <Field
            label="Email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
          />
          <Button type="submit" variant="secondary" loading={requesting} className="w-full">
            Request reset token
          </Button>
        </form>

        <form
          onSubmit={(e) => void handleConfirm(e)}
          className="space-y-4 border-t border-slate-200 pt-5"
        >
          <Field
            label="Reset token"
            required
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Paste your reset token"
          />
          <PasswordField
            label="New password"
            autoComplete="new-password"
            required
            minLength={8}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
          />
          <Button type="submit" size="lg" loading={confirming} className="w-full">
            Reset password
          </Button>
        </form>
      </div>
    </AuthShell>
  );
}
