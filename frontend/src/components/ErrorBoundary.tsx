import { Component, type ErrorInfo, type ReactNode } from "react";

type ErrorBoundaryProps = {
  children: ReactNode;
};

type ErrorBoundaryState = {
  error: Error | null;
};

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = {
    error: null,
  };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("Frontend render failure", error, errorInfo);
  }

  render() {
    if (this.state.error) {
      return (
        <section className="panel">
          <h1>Something went wrong</h1>
          <p className="error-text">{this.state.error.message}</p>
          <p className="muted">
            The page hit a runtime error. Refresh the page or return to another section while we fix it.
          </p>
        </section>
      );
    }
    return this.props.children;
  }
}
