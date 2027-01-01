/** The data behind a chart, for screen readers (every chart has one). */
export function DataTable({
  caption,
  columns,
  rows,
}: {
  caption: string
  columns: string[]
  rows: (string | number)[][]
}) {
  // sr-only lives on a wrapper: tables ignore overflow/height, so a hidden table would
  // otherwise still stretch the page's scroll height.
  return (
    <div className="sr-only">
      <table>
      <caption>{caption}</caption>
      <thead>
        <tr>
          {columns.map((c) => (
            <th key={c} scope="col">
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map(([head, ...rest], i) => (
          <tr key={i}>
            <th scope="row">{head}</th>
            {rest.map((cell, j) => (
              <td key={j}>{cell}</td>
            ))}
          </tr>
        ))}
      </tbody>
      </table>
    </div>
  )
}

