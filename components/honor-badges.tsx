/** Pure markup shared with the client-side athlete comparison. */
export function HonorBadges({ award, record, recordTie, locator }: {
  award: boolean;
  record: boolean;
  recordTie: boolean;
  locator?: string;
}) {
  if (!award && !record && !recordTie) return null;
  return (
    <span className="result-badges" title={locator ? `奖项与纪录依据 · ${locator}` : undefined}>
      {award && (
        <span className="result-badge result-badge--award" lang="ja">
          区間賞
        </span>
      )}
      {record && (
        <span className="result-badge result-badge--record" lang="ja">
          区間新
        </span>
      )}
      {recordTie && (
        <span className="result-badge result-badge--tie" lang="ja">区間タイ</span>
      )}
    </span>
  );
}
