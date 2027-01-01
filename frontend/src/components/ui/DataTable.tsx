import React, { useMemo, useState } from "react";
import { Search } from "lucide-react";

export interface ColumnDef<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  render: (row: T) => React.ReactNode;
}

export function DataTable<T>({
  data,
  columns,
  rowKey,
  onRowClick,
  searchable = false,
  searchPlaceholder = "Search...",
  searchFilter,
  selectable = false,
  selectedKeys,
  onToggleSelect,
  loading = false,
  empty,
  filterSlot,
}: {
  data: T[];
  columns: Array<ColumnDef<T>>;
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  searchable?: boolean;
  searchPlaceholder?: string;
  searchFilter?: (row: T, q: string) => boolean;
  selectable?: boolean;
  selectedKeys?: Set<string>;
  onToggleSelect?: (key: string) => void;
  loading?: boolean;
  empty?: React.ReactNode;
  filterSlot?: React.ReactNode;
}) {
  const [query, setQuery] = useState("");

  const rows = useMemo(() => {
    if (!searchable || !query.trim() || !searchFilter) return data;
    return data.filter((r) => searchFilter(r, query.trim().toLowerCase()));
  }, [data, searchable, query, searchFilter]);

  return (
    <div className="space-y-3">
      {(searchable || filterSlot) && (
        <div className="flex flex-wrap items-center justify-between gap-3">
          {searchable ? (
            <div className="flex w-full max-w-xs items-center gap-2 rounded-full border border-[var(--line)] bg-[var(--card-muted)] px-3.5 py-1.5">
              <Search className="h-4 w-4 text-[var(--ink-3)]" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={searchPlaceholder}
                className="w-full bg-transparent text-[13px] text-[var(--ink)] placeholder:text-[var(--ink-3)] focus:outline-none"
              />
            </div>
          ) : (
            <div />
          )}
          {filterSlot}
        </div>
      )}

      {loading ? (
        <div className="space-y-2 rounded-2xl border border-[var(--line)] p-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-10 animate-pulse rounded-xl bg-[var(--card-muted)]" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <>{empty}</>
      ) : (
        <div tabIndex={0} className="overflow-x-auto rounded-2xl border border-[var(--line)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)]">
          <table className="w-full border-collapse text-left text-[13px]">
            <thead className="sticky top-0 bg-[var(--card-muted)] text-[12px] font-semibold text-[var(--ink-2)]">
              <tr className="border-b border-[var(--line)]">
                {selectable && <th className="w-10 px-3 py-3" />}
                {columns.map((col) => (
                  <th
                    key={col.key}
                    className={`px-4 py-3 whitespace-nowrap ${
                      col.align === "right" ? "text-right" : "text-left"
                    }`}
                  >
                    {col.header}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const key = rowKey(row);
                const checked = selectedKeys?.has(key) ?? false;
                return (
                  <tr
                    key={key}
                    onClick={() => onRowClick?.(row)}
                    className={`border-b border-[var(--line)] last:border-b-0 transition ${
                      onRowClick ? "cursor-pointer hover:bg-[var(--card-muted)]" : "hover:bg-[var(--card-muted)]/60"
                    }`}
                  >
                    {selectable && (
                      <td className="px-3 py-3" onClick={(e) => e.stopPropagation()}>
                        <input
                          type="checkbox"
                          checked={checked}
                          aria-label={`Select row ${key}`}
                          onChange={() => onToggleSelect?.(key)}
                          className="h-4 w-4 accent-[var(--accent)]"
                        />
                      </td>
                    )}
                    {columns.map((col) => (
                      <td
                        key={col.key}
                        className={`px-4 py-3 whitespace-nowrap ${
                          col.align === "right" ? "text-right tabular-nums" : "text-left"
                        }`}
                      >
                        {col.render(row)}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
