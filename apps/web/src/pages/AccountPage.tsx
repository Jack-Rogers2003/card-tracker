import { type SyntheticEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Button } from "../components/Button";
import { PasswordField } from "../components/PasswordField";
import { FormError } from "./AuthShell";

export function AccountPage() {
  const { email, logout } = useAuth();
  const navigate = useNavigate();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [pwError, setPwError] = useState<string | null>(null);
  const [pwNotice, setPwNotice] = useState<string | null>(null);
  const [pwLoading, setPwLoading] = useState(false);

  const [deletePassword, setDeletePassword] = useState("");
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deleteLoading, setDeleteLoading] = useState(false);

  async function handleChangePassword(e: SyntheticEvent) {
    e.preventDefault();
    setPwError(null);
    setPwNotice(null);
    if (newPassword !== confirmPassword) {
      setPwError("New passwords do not match.");
      return;
    }
    setPwLoading(true);
    try {
      await api.changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setPwNotice("Password updated.");
    } catch (err) {
      setPwError(err instanceof Error ? err.message : "Could not update password.");
    } finally {
      setPwLoading(false);
    }
  }

  async function handleDeleteAccount(e: SyntheticEvent) {
    e.preventDefault();
    setDeleteError(null);
    setDeleteLoading(true);
    try {
      await api.deleteAccount(deletePassword);
      logout();
      void navigate("/", { replace: true });
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : "Could not delete account.");
    } finally {
      setDeleteLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-10 sm:px-6">
      <h1 className="text-3xl font-bold tracking-tight">Account settings</h1>
      <p className="mt-1 text-sm text-slate-600">Signed in as {email}</p>

      <section
        aria-labelledby="change-password-heading"
        className="mt-8 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <h2 id="change-password-heading" className="text-lg font-semibold">
          Change password
        </h2>
        <form onSubmit={(e) => void handleChangePassword(e)} className="mt-4 space-y-4">
          <FormError message={pwError} />
          {pwNotice && (
            <output aria-live="polite" className="block text-sm font-medium text-emerald-700">
              {pwNotice}
            </output>
          )}
          <PasswordField
            label="Current password"
            autoComplete="current-password"
            required
            value={currentPassword}
            onChange={(e) => setCurrentPassword(e.target.value)}
          />
          <PasswordField
            label="New password"
            autoComplete="new-password"
            required
            minLength={8}
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
          />
          <PasswordField
            label="Confirm new password"
            autoComplete="new-password"
            required
            minLength={8}
            value={confirmPassword}
            onChange={(e) => setConfirmPassword(e.target.value)}
          />
          <Button type="submit" loading={pwLoading}>
            Update password
          </Button>
        </form>
      </section>

      <section
        aria-labelledby="delete-account-heading"
        className="mt-8 rounded-2xl border border-rose-200 bg-white p-6 shadow-sm"
      >
        <h2 id="delete-account-heading" className="text-lg font-semibold text-rose-700">
          Delete account
        </h2>
        <p className="mt-1 text-sm text-slate-600">
          Permanently delete your account, collection entries, and active sessions.
        </p>
        <form onSubmit={(e) => void handleDeleteAccount(e)} className="mt-4 space-y-4">
          <FormError message={deleteError} />
          <PasswordField
            label="Confirm password"
            autoComplete="current-password"
            required
            value={deletePassword}
            onChange={(e) => setDeletePassword(e.target.value)}
          />
          <Button
            type="submit"
            variant="secondary"
            className="border-rose-300 text-rose-700 hover:bg-rose-50"
            loading={deleteLoading}
            disabled={!deletePassword}
          >
            Delete account
          </Button>
        </form>
      </section>
    </div>
  );
}
