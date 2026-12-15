import { Component, ErrorInfo, ReactNode } from 'react';
import { ServerErrorFallback } from '../pages/ServerUnavailablePage';

interface Props { children: ReactNode; }
interface State { hasError: boolean; }

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // Keep the diagnostic in the console; never render raw exception text to
    // the reader. A production error reporter can be wired here later.
    console.error('AuthoGraph UI error', error, info.componentStack);
  }

  render() {
    if (this.state.hasError) return <ServerErrorFallback />;
    return this.props.children;
  }
}
