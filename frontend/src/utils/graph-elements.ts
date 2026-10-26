import type {ElementDefinition} from 'cytoscape'
import type {GraphData,AttackPath} from '@/types'

export type GraphView = 'full' | 'path' | 'high-value'

export function formatDisplayLabel(name: string): string {
  if (!name) return ''
  const clean = name.replace(/@[A-Za-z0-9.-]+$/i, '')
  if (/^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$/.test(clean)) {
    return clean.slice(0, 8) + '...'
  }
  return clean
}

// Vector SVG definitions for high-fidelity radar nodes
export const SVG_ICONS = {
  hvt: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
    <defs>
      <radialGradient id="hvtG" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="#ef4444" stop-opacity="0.95"/>
        <stop offset="70%" stop-color="#b91c1c" stop-opacity="0.95"/>
        <stop offset="100%" stop-color="#450a0a" stop-opacity="1"/>
      </radialGradient>
      <filter id="hvtDrop" x="-20%" y="-20%" width="140%" height="140%">
        <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#ef4444" flood-opacity="0.8"/>
      </filter>
    </defs>
    <polygon points="50,4 92,26 92,74 50,96 8,74 8,26" fill="url(#hvtG)" stroke="#f87171" stroke-width="4" filter="url(#hvtDrop)"/>
    <path d="M30 65 L30 46 L40 54 L50 34 L60 54 L70 46 L70 65 Z" fill="#fbbf24" stroke="#fef08a" stroke-width="2"/>
    <rect x="28" y="66" width="44" height="5" rx="2.5" fill="#fbbf24"/>
  </svg>`,

  group: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
    <defs>
      <radialGradient id="grpG" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="#8b5cf6" stop-opacity="0.95"/>
        <stop offset="70%" stop-color="#5b21b6" stop-opacity="0.95"/>
        <stop offset="100%" stop-color="#2e1065" stop-opacity="1"/>
      </radialGradient>
      <filter id="grpDrop" x="-20%" y="-20%" width="140%" height="140%">
        <feDropShadow dx="0" dy="0" stdDeviation="3" flood-color="#8b5cf6" flood-opacity="0.6"/>
      </filter>
    </defs>
    <circle cx="50" cy="50" r="44" fill="url(#grpG)" stroke="#c084fc" stroke-width="4" filter="url(#grpDrop)"/>
    <circle cx="50" cy="38" r="12" fill="#f3e8ff"/>
    <path d="M28 70 C28 56 72 56 72 70 Z" fill="#f3e8ff"/>
    <circle cx="30" cy="42" r="8" fill="#d8b4fe"/>
    <path d="M16 68 C16 58 40 58 40 68 Z" fill="#d8b4fe"/>
    <circle cx="70" cy="42" r="8" fill="#d8b4fe"/>
    <path d="M60 68 C60 58 84 58 84 68 Z" fill="#d8b4fe"/>
  </svg>`,

  computer: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
    <defs>
      <radialGradient id="cmpG" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="#06b6d4" stop-opacity="0.95"/>
        <stop offset="70%" stop-color="#0891b2" stop-opacity="0.95"/>
        <stop offset="100%" stop-color="#164e63" stop-opacity="1"/>
      </radialGradient>
      <filter id="cmpDrop" x="-20%" y="-20%" width="140%" height="140%">
        <feDropShadow dx="0" dy="0" stdDeviation="3" flood-color="#06b6d4" flood-opacity="0.6"/>
      </filter>
    </defs>
    <rect x="8" y="10" width="84" height="60" rx="10" fill="url(#cmpG)" stroke="#67e8f9" stroke-width="4" filter="url(#cmpDrop)"/>
    <rect x="18" y="20" width="64" height="40" rx="4" fill="#083344"/>
    <rect x="44" y="70" width="12" height="12" fill="#22d3ee"/>
    <rect x="30" y="82" width="40" height="5" rx="2.5" fill="#22d3ee"/>
  </svg>`,

  user: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
    <defs>
      <radialGradient id="usrG" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="#3b82f6" stop-opacity="0.95"/>
        <stop offset="70%" stop-color="#1d4ed8" stop-opacity="0.95"/>
        <stop offset="100%" stop-color="#1e3a8a" stop-opacity="1"/>
      </radialGradient>
      <filter id="usrDrop" x="-20%" y="-20%" width="140%" height="140%">
        <feDropShadow dx="0" dy="0" stdDeviation="3" flood-color="#3b82f6" flood-opacity="0.6"/>
      </filter>
    </defs>
    <circle cx="50" cy="50" r="44" fill="url(#usrG)" stroke="#93c5fd" stroke-width="4" filter="url(#usrDrop)"/>
    <circle cx="50" cy="38" r="14" fill="#eff6ff"/>
    <path d="M24 74 C24 56 76 56 76 74 Z" fill="#eff6ff"/>
  </svg>`,

  attacker: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
    <defs>
      <radialGradient id="atkG" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stop-color="#f59e0b" stop-opacity="0.95"/>
        <stop offset="70%" stop-color="#b45309" stop-opacity="0.95"/>
        <stop offset="100%" stop-color="#78350f" stop-opacity="1"/>
      </radialGradient>
      <filter id="atkDrop" x="-20%" y="-20%" width="140%" height="140%">
        <feDropShadow dx="0" dy="0" stdDeviation="4" flood-color="#f59e0b" flood-opacity="0.7"/>
      </filter>
    </defs>
    <polygon points="50,6 94,50 50,94 6,50" fill="url(#atkG)" stroke="#fde047" stroke-width="4" filter="url(#atkDrop)"/>
    <circle cx="50" cy="50" r="18" fill="none" stroke="#fef08a" stroke-width="3"/>
    <line x1="50" y1="24" x2="50" y2="76" stroke="#fef08a" stroke-width="3"/>
    <line x1="24" y1="50" x2="76" y2="50" stroke="#fef08a" stroke-width="3"/>
  </svg>`
}

export function toDataUri(svg: string): string {
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`
}

export interface NodePosition {
  x: number
  y: number
}

export const RADAR_RADII = {
  tier0: 0,
  tier1: 185,
  tier2: 295,
  tier3: 400,
  tier4: 510,
} as const

export function calculateRadarPositions(elements: ElementDefinition[]): Map<string, NodePosition> {
  const positions = new Map<string, NodePosition>()
  const nodes = elements.filter(el => !el.data.source)

  const tier0: ElementDefinition[] = [] // HVTs
  const tier1: ElementDefinition[] = [] // Groups
  const tier2: ElementDefinition[] = [] // Computers
  const tier3: ElementDefinition[] = [] // Users
  const tier4: ElementDefinition[] = [] // Attacker / Virtual / Others

  for (const n of nodes) {
    const isHvt = n.data.highValue || (n.classes && n.classes.includes('hvt'))
    if (isHvt) {
      tier0.push(n)
    } else if (n.data.type === 'Group') {
      tier1.push(n)
    } else if (n.data.type === 'Computer') {
      tier2.push(n)
    } else if (n.data.type === 'User') {
      tier3.push(n)
    } else {
      tier4.push(n)
    }
  }

  // Tier 0 (Domain Admins / Center)
  if (tier0.length === 1) {
    positions.set(String(tier0[0].data.id), { x: 0, y: 0 })
  } else if (tier0.length > 1) {
    tier0.forEach((n, i) => {
      const angle = (2 * Math.PI * i) / tier0.length - Math.PI / 2
      positions.set(String(n.data.id), {
        x: Math.round(35 * Math.cos(angle)),
        y: Math.round(35 * Math.sin(angle)),
      })
    })
  }

  const placeOnRing = (ringNodes: ElementDefinition[], radius: number, offsetAngle: number) => {
    const count = ringNodes.length
    if (count === 0) return
    ringNodes.forEach((n, i) => {
      const angle = offsetAngle + (2 * Math.PI * i) / count
      positions.set(String(n.data.id), {
        x: Math.round(radius * Math.cos(angle)),
        y: Math.round(radius * Math.sin(angle)),
      })
    })
  }

  placeOnRing(tier1, RADAR_RADII.tier1, -Math.PI / 2)
  placeOnRing(tier2, RADAR_RADII.tier2, -Math.PI / 2 + 0.3)
  placeOnRing(tier3, RADAR_RADII.tier3, -Math.PI / 2 + 0.6)
  placeOnRing(tier4, RADAR_RADII.tier4, -Math.PI / 2 + 0.9)

  return positions
}

export function buildGraphElements(
  graph: GraphData,
  path: AttackPath | null,
  view: GraphView,
  nodeType = 'all',
  relation = 'all',
  limit = 500,
  hideContainers = true
) {
  const pathIds = new Set(path ? [path.sourceId, path.targetId, ...path.actions.flatMap(a => [a.sourceId, a.targetId])] : [])
  const hvt = new Set(graph.nodes.filter(n => n.highValue).map(n => n.id))

  const relevant = new Set(hvt)
  for (const edge of graph.edges) {
    if (hvt.has(edge.target)) relevant.add(edge.source)
    if (hvt.has(edge.source)) relevant.add(edge.target)
    if (pathIds.has(edge.target)) relevant.add(edge.source)
    if (pathIds.has(edge.source)) relevant.add(edge.target)
  }

  const matched = graph.nodes.filter(n => {
    if (hideContainers && n.type === 'Container') return false
    if (nodeType !== 'all' && n.type !== nodeType) return false
    if (view === 'path') {
      return pathIds.has(n.id)
    }
    if (view === 'high-value') {
      return relevant.has(n.id)
    }
    return true
  })

  // Limit node count in path/high-value view to keep focus and prevent hairball
  const effectiveLimit = view === 'path' ? matched.length : view === 'high-value' ? Math.min(60, limit) : limit
  const visible = matched.slice(0, effectiveLimit)
  const ids = new Set(visible.map(n => n.id))

  const elements: ElementDefinition[] = visible.map(n => ({
    data: {
      id: n.id,
      label: formatDisplayLabel(n.name),
      fullName: n.name,
      type: n.type,
      highValue: n.highValue
    },
    classes: [
      n.type.toLowerCase(),
      pathIds.has(n.id) ? 'path-node' : '',
      n.highValue ? 'hvt' : '',
      n.type === 'Virtual' || n.id.toLowerCase().includes('attacker') ? 'attacker' : ''
    ].filter(Boolean).join(' ')
  }))

  graph.edges
    .filter(e => ids.has(e.source) && ids.has(e.target) && (relation === 'all' || relation === e.relationship))
    .filter(e => view !== 'path' || e.relationship === 'MemberOf' || !path?.actions.some(a => a.sourceId === e.source && a.targetId === e.target))
    .forEach(e => elements.push({
      data: { id: e.id, source: e.source, target: e.target, label: e.relationship },
      classes: 'relation'
    }))

  path?.actions.forEach((a, idx) => {
    if(!ids.has(a.sourceId) || !ids.has(a.targetId) || (relation !== 'all' && relation !== a.actionType))return
    elements.push({
      data: {
        id: 'action:' + a.actionId,
        source: a.sourceId,
        target: a.targetId,
        label: a.actionType,
        stepBadge: `[${idx + 1}]`
      },
      classes: 'path-edge'
    })
  })

  return { elements, matched: matched.length, visible: visible.length, limited: matched.length > visible.length }
}
