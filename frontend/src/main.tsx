import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import './index.css'

class ErrorBoundary extends React.Component<{children:React.ReactNode}, {error:Error|null}> {
  state = {error: null};
  static getDerivedStateFromError(error: Error) { return {error}; }
  render() {
    if (this.state.error) return <div className="workspace"><h1 className="text-2xl font-bold">Chưa thể hiển thị giao diện</h1><p className="text-neutral my-4">Tải lại trang để thử khôi phục phiên xem.</p><button className="primary-button" onClick={()=>window.location.reload()}>Tải lại trang</button><details className="evidence"><summary>Chi tiết lỗi kỹ thuật</summary><pre>{(this.state.error as Error).stack}</pre></details></div>;
    return this.props.children;
  }
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>,
)
