import { Component, type ErrorInfo, type ReactNode } from "react";
import { Button } from "./Button";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
}

export class ErrorBoundary extends Component<Props, State> {
  override state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("Unhandled UI error:", error, info.componentStack);
  }

  override render(): ReactNode {
    if (!this.state.hasError) return this.props.children;
    return (
      <div
        role="alert"
        className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-4 text-center text-slate-900"
      >
        <h1 className="text-2xl font-bold tracking-tight">Something went wrong</h1>
        <p className="mt-2 max-w-md text-sm text-slate-600">
          An unexpected error occurred while rendering this page. Reloading usually fixes it.
        </p>
        <div className="mt-6 flex gap-3">
          <Button onClick={() => window.location.reload()}>Reload page</Button>
          <Button
            variant="secondary"
            onClick={() => {
              this.setState({ hasError: false });
              window.location.assign("/");
            }}
          >
            Go home
          </Button>
        </div>
      </div>
    );
  }
}
