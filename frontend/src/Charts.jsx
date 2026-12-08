import {
  Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'

const nf = new Intl.NumberFormat('en-US')
const COLORS = { High: '#ff647c', Medium: '#f6b94a', Low: '#41d6a3' }

function shortTime(value) {
  if (!value) return '—'
  return value.length > 16 ? value.slice(5, 16) : value
}

function ChartTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  return (
    <div className="chart-tooltip">
      <strong>{label}</strong>
      {payload.map((item) => <div key={item.dataKey}><i style={{ background: item.color }} />{item.name}<b>{nf.format(item.value || 0)}</b></div>)}
    </div>
  )
}

export function ActivityChart({ trend, selectedTimestamp }) {
  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={trend} margin={{ top: 8, right: 12, bottom: 0, left: -18 }}>
        <defs>
          <linearGradient id="normalGradient" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#41d6a3" stopOpacity={0.19} /><stop offset="100%" stopColor="#41d6a3" stopOpacity={0} /></linearGradient>
          <linearGradient id="anomalyGradient" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#ff647c" stopOpacity={0.22} /><stop offset="100%" stopColor="#ff647c" stopOpacity={0} /></linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke="#202a3a" strokeDasharray="3 5" />
        <XAxis dataKey="timestamp" tickFormatter={shortTime} tickLine={false} axisLine={false} minTickGap={44} tick={{ fill: '#77869d', fontSize: 10 }} />
        <YAxis tickLine={false} axisLine={false} tick={{ fill: '#77869d', fontSize: 10 }} />
        <Tooltip content={<ChartTooltip />} />
        {selectedTimestamp && <ReferenceLine x={selectedTimestamp} stroke="#6b8494" strokeDasharray="3 4" />}
        <Area type="monotone" dataKey="Normal" stroke="#41d6a3" strokeWidth={1.8} fill="url(#normalGradient)" />
        <Area type="monotone" dataKey="Anomaly" stroke="#ff647c" strokeWidth={2} fill="url(#anomalyGradient)" />
        <Area type="monotone" dataKey="Unscored" stroke="#8292a9" strokeWidth={1.2} strokeDasharray="4 4" fill="transparent" />
      </AreaChart>
    </ResponsiveContainer>
  )
}

export function RiskGauge({ data, alerts }) {
  return (
    <div className="health-gauge">
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie data={data} dataKey="value" cx="50%" cy="50%" innerRadius="76%" outerRadius="92%" startAngle={90} endAngle={-270} paddingAngle={alerts ? 3 : 0}>
            {data.map((item) => <Cell key={item.name} fill={COLORS[item.name]} stroke="none" />)}
          </Pie>
        </PieChart>
      </ResponsiveContainer>
      <div className="gauge-center"><strong>{alerts}</strong><span>ALERTS</span></div>
    </div>
  )
}
