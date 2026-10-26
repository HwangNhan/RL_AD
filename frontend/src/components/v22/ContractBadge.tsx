import {AlertTriangle,ShieldCheck} from 'lucide-react'
import {V22_CONTRACT} from '@/services/v22-controlled'

/** Names the evaluation contract of a result so exploratory and controlled runs are never mistaken for each other. */
export default function ContractBadge({contract,compact=false}:{contract:string|null|undefined;compact?:boolean}) {
  if (contract===V22_CONTRACT) {
    return <span className="contract-badge controlled" data-testid="contract-badge"><ShieldCheck size={13}/>V2.2 Controlled{!compact && ' · synthetic overlay'}</span>
  }
  return <span className="contract-badge exploratory" data-testid="contract-badge"><AlertTriangle size={13}/>Exploratory{!compact && ' · không dùng để kết luận V2.2'}</span>
}
