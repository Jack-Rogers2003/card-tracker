import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { Layout } from "./Layout";

const mockResetDemoState = vi.fn();
const mockAuthenticate = vi.fn().mockResolvedValue(undefined);
const mockLogout = vi.fn();

vi.mock("../api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api/client")>();
  return { ...actual, IS_DEMO: true };
});

vi.mock("../demo/client", () => ({
  resetDemoState: () => mockResetDemoState(),
}));

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({
    isAuthenticated: false,
    email: null,
    isReady: true,
    authenticate: mockAuthenticate,
    logout: mockLogout,
  }),
}));

describe("Layout (demo mode)", () => {
  beforeEach(() => {
    mockResetDemoState.mockClear();
    mockAuthenticate.mockClear();
  });

  it("renders a single demo banner and resets state with feedback", async () => {
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <Layout />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const resetButtons = screen.getAllByRole("button", { name: "Reset demo" });
    expect(resetButtons).toHaveLength(1);
    const resetButton = resetButtons[0];
    if (!resetButton) throw new Error("Expected Reset demo button to be rendered");

    await userEvent.click(resetButton);
    expect(mockResetDemoState).toHaveBeenCalledTimes(1);
    expect(mockAuthenticate).toHaveBeenCalledWith("login", "demo@example.com", "demo");
    expect(await screen.findByText("Demo reset!")).toBeInTheDocument();
  });
});
