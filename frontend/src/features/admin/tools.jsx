import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, errorText } from '../../api/client'
import { useApi } from '../../api/useApi'
import { useStore } from '../../app/store'
import { Content, Empty, Pager } from '../../components/ui'

export function useMutation() {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const { notify } = useStore()
  async function run(action, done, message = 'Saved.') {
    setBusy(true); setError('')
    try {
      const { data } = await action(api)
      done?.(data)
      if (message) notify(message)
    } catch (error) { setError(errorText(error)) }
    finally { setBusy(false) }
  }
  return { error, busy, run }
}

export function Heading({ title, back, add, addLabel }) {
  return <div className="admin-heading">
    <div>{back && <Link className="text-link" to={back}>Back to {back.split('/').at(-1)}</Link>}<h1>{title}</h1></div>
    {add && <Link className="button primary" to={add}>{addLabel}</Link>}
  </div>
}

export function DataTable({ columns, rows }) {
  return <div className="table-wrap"><table><thead><tr>{columns.map(([name]) => <th key={name} scope="col">{name}</th>)}</tr></thead><tbody>
    {rows.map(row => <tr key={row.id}>{columns.map(([name, render]) => <td key={name}>{render(row)}</td>)}</tr>)}
  </tbody></table></div>
}

export function PagedTable({ path, columns, empty = 'No records found', action }) {
  const [page, setPage] = useState(1)
  const request = useApi(path + (path.includes('?') ? '&' : '?') + 'page=' + page)
  return <Content request={request}>{data => data.total || page > 1 ? <>
    {action ? action(data.items, request.reload) : <DataTable rows={data.items} columns={columns} />}
    <Pager page={page} total={data.total} limit={data.limit} onChange={setPage} />
  </> : <Empty title={empty} />}</Content>
}

export function SearchBar({ label, onChange }) {
  return <form className="admin-filters" onSubmit={event => {
    event.preventDefault()
    onChange(new FormData(event.currentTarget).get('search').trim())
  }}>
    <label>{label}<input name="search" maxLength={120} type="search" onChange={event => { if (!event.target.value) onChange('') }} /></label>
    <button className="button outline">Search</button>
  </form>
}

export const major = amount => amount == null ? '' : String(amount / 100)
export const minor = value => Math.round(Number(value) * 100)
export const optionalNumber = value => value === '' || value == null ? null : Number(value)

