import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AccountPage } from "./AccountPage";

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    email: "collector@example.com",
    isReady: true,
    isAuthenticated: true,
    authenticate: vi.fn(),
    logout: vi.fn(),
  }),
}));

describe("AccountPage", () => {
  it("renders password change and account deletion forms", () => {
    render(
      <MemoryRouter>
        <AccountPage />
      </MemoryRouter>,
    );

    expect(screen.getByRole("heading", { name: "Account settings" })).toBeInTheDocument();
    expect(screen.getByText("Signed in as collector@example.com")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Update password" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete account" })).toBeDisabled();
  });
});
