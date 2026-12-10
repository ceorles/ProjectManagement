import { useState } from 'react'
import { ClipboardList, Plus } from 'lucide-react'
import { Link } from 'react-router-dom'
import { StatusBadge } from '../../components/common/Badge'
import Button from '../../components/common/Button'
import DataTable from '../../components/common/DataTable'
import { EmptyState, QueryBoundary } from '../../components/common/Feedback'
import { SearchInput } from '../../components/common/FormControls'
import PageHeader from '../../components/common/PageHeader'
import Pagination from '../../components/common/Pagination'
import ReservationActions from '../../components/reservations/ReservationActions'
import '../../components/reservations/reservations.css'
import { POLL } from '../../config'
import { useApiQuery } from '../../hooks/useApiQuery'
import { useAuth } from '../../hooks/useAuth'
import { useDebounce } from '../../hooks/useDebounce'
import { useFormDraft } from '../../hooks/useFormDraft'
import { useLibrary } from '../../hooks/useLibrary'
import { reservationService } from '../../services'
import { RESERVATION_STATUS } from '../../utils/constants'
import { formatFriendlyDate, formatTimeRange } from '../../utils/datetime'
import { PROGRAMS, STUDENT_CLASSIFICATIONS } from '../../utils/studentInfo'

const NO_FILTERS = { search: '', date: '', status: '', program: '', classification: '' }

/** Every reservation in the system, searchable and filterable. Staff only. */
export default function ManageReservationsPage() {
  const { now } = useLibrary()
  const { canManageReservations } = useAuth()
  // Filters are remembered, so a refresh shows the same list.
  const { values: filters, setField, setValues } = useFormDraft('reservation-filters', NO_FILTERS)
  const [page, setPage] = useState(1)
  const search = useDebounce(filters.search.trim())
  const isVisitor = filters.classification === 'visitor'
  const program = isVisitor ? '' : filters.program

  const query = useApiQuery(
    () => reservationService.list({
      search, date: filters.date, status: filters.status,
      program, classification: filters.classification,
      page, ordering: '-start_at',
    }),
    [search, filters.date, filters.status, program, filters.classification, page],
    { interval: POLL.reservations, keepPrevious: true },
  )

  const change = (name) => (eventOrValue) => {
    setField(name, eventOrValue?.target ? eventOrValue.target.value : eventOrValue)
    setPage(1)
  }
  const filtered = Object.values(filters).some(Boolean)

  const columns = [
    {
      key: 'resource', header: 'Reservation', primary: true,
      render: (row) => (
        <>
          <Link to={`/reservations/${row.id}`} className="strong">{row.resource.name}</Link>
          <span className="muted small"> · {row.resource.location}</span>
          {row.purpose && row.resource_type === 'seat' && (
            <span className="muted small" style={{ display: 'block' }}>Reason: {row.purpose}</span>
          )}
        </>
      ),
    },
    {
      key: 'student', header: 'Student',
      render: (row) => (
        <span>
          {row.student.full_name}
          {row.student.student_id && <span className="muted small"> · {row.student.student_id}</span>}
        </span>
      ),
    },
    {
      key: 'classification', header: 'Program / Department & Classification',
      render: ({ student }) => {
        const label = student.classification_label ?? STUDENT_CLASSIFICATIONS.regular
        const program = student.classification !== 'visitor' && (student.program_code || student.program)
        return (
          <span title={program ? student.program : undefined}>
            {program && <>{program} · </>}{label}
          </span>
        )
      },
    },
    {
      key: 'when', header: 'When',
      render: (row) => (
        <span>
          {formatFriendlyDate(row.date, now.date)}, {formatTimeRange(row.start_time, row.end_time)}
        </span>
      ),
    },
    { key: 'code', header: 'Code', render: (row) => <span className="mono small">{row.code}</span> },
    { key: 'status', header: 'Status', render: (row) => <StatusBadge status={row.status} /> },
    {
      key: 'actions', header: 'Actions',
      render: (row) => <ReservationActions reservation={row} onChanged={query.refetch} />,
    },
  ]

  return (
    <>
      <PageHeader
        title="Reservations"
        description="Review pending requests, and monitor, check in and cancel reservations."
        actions={canManageReservations && <Button to="/seats" icon={Plus}>New reservation</Button>}
      />

      <section className="card reservation-management">
        <div className="toolbar">
          <SearchInput value={filters.search} onChange={change('search')}
            placeholder="Search student, ID, code or seat" />
          <input type="date" className="input" aria-label="Date" value={filters.date}
            onChange={change('date')} />
          <select className="input select" aria-label="Status" value={filters.status}
            onChange={change('status')}>
            <option value="">All statuses</option>
            {Object.entries(RESERVATION_STATUS).map(([value, meta]) => (
              <option key={value} value={value}>{meta.label}</option>
            ))}
          </select>
          <div className="reservation-filters">
            <select className="input select" aria-label="Program / department" value={program}
              disabled={isVisitor} onChange={change('program')}>
              <option value="">{isVisitor ? 'Program does not apply to visitors' : 'All programs / departments'}</option>
              {PROGRAMS.map((name) => <option key={name} value={name}>{name}</option>)}
            </select>
            <select className="input select" aria-label="Student classification" value={filters.classification}
              onChange={change('classification')}>
              <option value="">All classifications</option>
              {Object.entries(STUDENT_CLASSIFICATIONS).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
            {filtered && (
              <Button variant="ghost" size="sm" onClick={() => { setValues(NO_FILTERS); setPage(1) }}>
                Clear filters
              </Button>
            )}
          </div>
        </div>

        <QueryBoundary query={query} loadingLabel="Loading reservations...">
          {(data) => (data.results.length === 0 ? (
            <EmptyState
              icon={ClipboardList}
              title={filtered ? 'No reservations match these filters' : 'No reservations yet'}
              description={filtered
                ? 'Try a different search or change the filters.'
                : 'Reservations made by students and staff appear here.'}
            />
          ) : (
            <>
              <DataTable columns={columns} rows={data.results} caption="Reservations" />
              <Pagination page={page} count={data.count} onChange={setPage} />
            </>
          ))}
        </QueryBoundary>
      </section>
    </>
  )
}
