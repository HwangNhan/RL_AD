import { useState, useEffect } from 'react';
import { Shield, Activity, TrendingUp, AlertTriangle } from 'lucide-react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend
} from 'recharts';
import './index.css';

function App() {
  const [metrics, setMetrics] = useState(null);
  const [trainingData, setTrainingData] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [activeTab, setActiveTab] = useState('overview');

  useEffect(() => {
    // Fetch data from FastAPI backend
    const fetchData = async () => {
      try {
        const [metricsRes, trainingRes] = await Promise.all([
          fetch('http://localhost:8000/api/metrics'),
          fetch('http://localhost:8000/api/training-episodes')
        ]);

        if (!metricsRes.ok || !trainingRes.ok) {
          throw new Error('Failed to fetch data from backend');
        }

        const metricsData = await metricsRes.json();
        const trainingDataRaw = await trainingRes.json();

        // Calculate moving average for smoothing
        const windowSize = 50;
        const smoothedData = trainingDataRaw.map((row, index, array) => {
          if (index < windowSize) return row;
          const slice = array.slice(index - windowSize, index);
          const avgReward = slice.reduce((sum, item) => sum + item.reward, 0) / windowSize;
          return { ...row, movingAvg: avgReward };
        }).filter((_, index) => index >= windowSize);

        setMetrics(metricsData);
        setTrainingData(smoothedData);
        setLoading(false);
      } catch (err) {
        console.error(err);
        setError("Không thể kết nối đến Backend. Hãy đảm bảo api/main.py đang chạy.");
        setLoading(false);
      }
    };

    fetchData();
  }, []);

  if (loading) {
    return <div className="dashboard-container" style={{ justifyContent: 'center', alignItems: 'center' }}><h2>Đang tải dữ liệu...</h2></div>;
  }

  if (error) {
    return <div className="dashboard-container" style={{ justifyContent: 'center', alignItems: 'center' }}><h2 style={{ color: 'red' }}>{error}</h2></div>;
  }

  const winRate = metrics?.metrics?.win_rate ? (metrics.metrics.win_rate * 100).toFixed(1) : "0.0";
  const avgSteps = metrics?.metrics?.mean_episode_length ? metrics.metrics.mean_episode_length.toFixed(1) : "0.0";
  const detectionRate = metrics?.metrics?.detection_rate !== undefined
    ? (metrics.metrics.detection_rate * 100).toFixed(1)
    : "N/A";

  return (
    <div className="dashboard-container">
      {/* Sidebar */}
      <div className="sidebar">
        <div className="logo">RL-ADPath</div>
        <div 
          className={`menu-item ${activeTab === 'overview' ? 'active' : ''}`}
          onClick={() => setActiveTab('overview')}
        ><Activity size={20} /> Tổng quan</div>
        <div 
          className={`menu-item ${activeTab === 'network' ? 'active' : ''}`}
          onClick={() => setActiveTab('network')}
        ><Shield size={20} /> Mạng Active Directory</div>
        <div 
          className={`menu-item ${activeTab === 'training' ? 'active' : ''}`}
          onClick={() => setActiveTab('training')}
        ><TrendingUp size={20} /> Huấn luyện (Training)</div>
        <div 
          className={`menu-item ${activeTab === 'chokepoints' ? 'active' : ''}`}
          onClick={() => setActiveTab('chokepoints')}
        ><AlertTriangle size={20} /> Điểm nghẽn (Choke Points)</div>
      </div>

      {/* Main Content */}
      <div className="main-content">
        <div className="header">
          <h1>Active Directory Attack Intelligence</h1>
          <p style={{ color: 'var(--text-secondary)' }}>Môi trường RL: MaskablePPO Agent</p>
        </div>

        {activeTab === 'overview' && (
          <>
            <div className="stats-grid">
              <div className="stat-card">
                <div className="stat-title">Win Rate</div>
                <div className="stat-value glow-green">{winRate}%</div>
              </div>
              <div className="stat-card">
                <div className="stat-title">Avg Episode Length</div>
                <div className="stat-value glow-cyan">{avgSteps} bước</div>
              </div>
              <div className="stat-card">
                <div className="stat-title">Detection Rate</div>
                <div className="stat-value glow-orange">{detectionRate}%</div>
              </div>
              <div className="stat-card">
                <div className="stat-title">Choke Points Found</div>
                <div className="stat-value glow-purple">
                  {metrics?.remediation
                    ? metrics.remediation.filter(r => r.verified_cut).length
                    : "—"}
                </div>
              </div>
            </div>

            <div className="charts-grid">
              <div className="chart-card" style={{ height: '400px' }}>
                <h3>Reward Convergence (Moving Average)</h3>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={trainingData}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="episode" tick={{ fill: '#94a3b8' }} />
                    <YAxis tick={{ fill: '#94a3b8' }} domain={['dataMin', 'dataMax']} />
                    <Tooltip 
                      contentStyle={{ backgroundColor: '#10182d', border: '1px solid rgba(255,255,255,0.1)' }}
                      itemStyle={{ color: '#00f0ff' }}
                    />
                    <Legend />
                    <Line type="monotone" dataKey="movingAvg" stroke="#00f0ff" strokeWidth={2} dot={false} name="Reward (50-ep SMA)"/>
                  </LineChart>
                </ResponsiveContainer>
              </div>
              
              <div className="chart-card">
                <h3>Training Statistics</h3>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '20px', marginTop: '30px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-color)', paddingBottom: '10px' }}>
                    <span style={{ color: 'var(--text-secondary)' }}>Total Timesteps</span>
                    <span style={{ fontWeight: 'bold' }}>{metrics?.actual_timesteps?.toLocaleString() || 30000}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-color)', paddingBottom: '10px' }}>
                    <span style={{ color: 'var(--text-secondary)' }}>Training Seed</span>
                    <span style={{ fontWeight: 'bold' }}>{metrics?.seed || 42}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-color)', paddingBottom: '10px' }}>
                    <span style={{ color: 'var(--text-secondary)' }}>Evaluation Episodes</span>
                    <span style={{ fontWeight: 'bold' }}>{metrics?.evaluation_episodes || 1000}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-color)', paddingBottom: '10px' }}>
                    <span style={{ color: 'var(--text-secondary)' }}>Mean Reward</span>
                    <span style={{ fontWeight: 'bold', color: 'var(--accent-green)' }}>
                      {metrics?.metrics?.mean_reward ? `+${metrics.metrics.mean_reward.toFixed(1)}` : 0}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </>
        )}

        {activeTab === 'network' && (
          <div className="chart-card" style={{ height: '500px', display: 'flex', justifyContent: 'center', alignItems: 'center' }}>
            <div style={{ textAlign: 'center', color: 'var(--text-secondary)' }}>
              <Shield size={64} style={{ margin: '0 auto 20px', color: 'var(--accent-cyan)' }} opacity={0.5} />
              <h2>Đồ thị Mạng Active Directory</h2>
              <p>Phần này sẽ hiển thị Network Graph (Node/Edge). Đang chờ dữ liệu thực tế từ Sinh viên 1 & 2.</p>
            </div>
          </div>
        )}

        {activeTab === 'training' && (
          <div className="chart-card" style={{ height: '500px', display: 'flex', justifyContent: 'center', alignItems: 'center' }}>
            <div style={{ textAlign: 'center', color: 'var(--text-secondary)' }}>
              <TrendingUp size={64} style={{ margin: '0 auto 20px', color: 'var(--accent-purple)' }} opacity={0.5} />
              <h2>Phân tích Huấn luyện chuyên sâu</h2>
              <p>Mô đun so sánh Multi-seed (42, 123, 999) sẽ được hiển thị tại đây.</p>
            </div>
          </div>
        )}

        {activeTab === 'chokepoints' && (
          <div className="chart-card" style={{ height: '500px', display: 'flex', justifyContent: 'center', alignItems: 'center' }}>
            <div style={{ textAlign: 'center', color: 'var(--text-secondary)' }}>
              <AlertTriangle size={64} style={{ margin: '0 auto 20px', color: 'var(--accent-orange)' }} opacity={0.5} />
              <h2>Điểm nghẽn Bảo mật (Choke Points)</h2>
              <p>Chức năng phân tích tắt nghẽn (Cuts analysis) đang được xây dựng.</p>
            </div>
          </div>
        )}

      </div>
    </div>
  );
}

export default App;
