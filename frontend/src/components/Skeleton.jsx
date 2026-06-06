export function SkeletonCard() {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-6">
      <div className="skeleton w-10 h-10 rounded-lg mb-4" />
      <div className="skeleton w-20 h-7 mb-2" />
      <div className="skeleton w-28 h-4" />
    </div>
  );
}

export function SkeletonRow() {
  return (
    <div className="flex items-center gap-4 p-4 border-b border-gray-100">
      <div className="skeleton w-8 h-8 rounded-full" />
      <div className="flex-1">
        <div className="skeleton w-40 h-4 mb-2" />
        <div className="skeleton w-24 h-3" />
      </div>
      <div className="skeleton w-16 h-5 rounded-full" />
    </div>
  );
}

export function SkeletonTable({ rows = 5 }) {
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100">
      {Array.from({ length: rows }).map((_, i) => (
        <SkeletonRow key={i} />
      ))}
    </div>
  );
}
