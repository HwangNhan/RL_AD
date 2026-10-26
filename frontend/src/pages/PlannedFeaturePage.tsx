import { HardHat } from 'lucide-react'

export default function PlannedFeaturePage({ feature, module }: { feature: string, module: string }) {
  return (
    <div className="flex-1 h-full flex flex-col items-center justify-center bg-background p-8 text-center">
      <div className="w-20 h-20 bg-panel border-2 border-dashed border-border rounded-full flex items-center justify-center mb-6">
        <HardHat size={32} className="text-warning" />
      </div>
      <h1 className="text-2xl font-bold mb-2">{feature}</h1>
      <div className="inline-flex items-center gap-2 px-3 py-1 bg-warning/10 text-warning rounded-full text-xs font-bold uppercase tracking-wider border border-warning/20 mb-6">
        Chức năng dự kiến
      </div>
      <p className="text-neutral max-w-md">
        Chức năng này cần <strong>{module}</strong> được triển khai ở phía xử lý. 
        Chưa triển khai giao diện chức năng này. Chưa có kết quả để hiển thị tại đây.
      </p>
    </div>
  )
}
