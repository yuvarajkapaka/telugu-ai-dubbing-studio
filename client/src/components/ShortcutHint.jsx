/** A quiet one-line legend of keyboard shortcuts; hidden on touch-only screens. */
export default function ShortcutHint({ items }) {
  return (
    <p className="pp-hint hidden flex-wrap gap-x-3 gap-y-1 [@media(hover:hover)]:flex">
      {items.map(([mod, key, label]) => (
        <span key={label} className="inline-flex items-center gap-1">
          <kbd className="pp-kbd">{mod}</kbd>
          {key && <kbd className="pp-kbd">{key}</kbd>}
          <span>{label}</span>
        </span>
      ))}
    </p>
  );
}
