import React from "react";
import { ui } from "../../styles/theme";
import { RotateCcw } from "lucide-react";
import Icon from "./Icon";

// Keeps a crash in one page from blanking the whole app: shows a short message in its place, with a way to try again.
// Keyed by the page in App.js, so moving to another page and back starts it fresh.
export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error("Page error:", error, info?.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div style={ui.page}>
        <div style={ui.alert}>
          This page hit an error and stopped: {String(this.state.error.message || this.state.error)}.{" "}
          <button type="button" style={ui.linkBtn} onClick={() => this.setState({ error: null })}><Icon as={RotateCcw} />Try again</button>
        </div>
      </div>
    );
  }
}
