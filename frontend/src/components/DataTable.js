import React, { useMemo, useState } from 'react';
import {
  Paper,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TableSortLabel,
  TextField,
} from '@mui/material';
import EmptyState from './EmptyState';

export default function DataTable({
  columns,
  rows,
  getRowId = (row) => row.id,
  filterPlaceholder = 'Filter rows',
  emptyTitle = 'No results',
  emptyDescription = 'There are no rows to display.',
}) {
  const [filter, setFilter] = useState('');
  const [sort, setSort] = useState({ key: '', direction: 'asc' });

  const visibleRows = useMemo(() => {
    const query = filter.trim().toLowerCase();
    const filtered = (rows || []).filter((row) => (
      !query || columns.some((column) => {
        const value = column.sortValue ? column.sortValue(row) : row[column.key];
        return String(value ?? '').toLowerCase().includes(query);
      })
    ));
    if (!sort.key) {
      return filtered;
    }
    const column = columns.find((item) => item.key === sort.key);
    if (!column) {
      return filtered;
    }
    const getValue = (row) => column.sortValue
      ? column.sortValue(row)
      : row[column.key];
    return [...filtered].sort((left, right) => {
      const a = getValue(left);
      const b = getValue(right);
      const comparison = typeof a === 'number' && typeof b === 'number'
        ? a - b
        : String(a ?? '').localeCompare(String(b ?? ''), undefined, { numeric: true });
      return sort.direction === 'asc' ? comparison : -comparison;
    });
  }, [columns, filter, rows, sort]);

  const toggleSort = (key) => {
    setSort((current) => ({
      key,
      direction: current.key === key && current.direction === 'asc' ? 'desc' : 'asc',
    }));
  };

  return (
    <Paper className="panel" variant="outlined">
      <div className="data-table-toolbar">
        <TextField
          size="small"
          label={filterPlaceholder}
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        />
      </div>
      {visibleRows.length === 0 ? (
        <div className="table-empty">
          <EmptyState title={emptyTitle} description={emptyDescription} />
        </div>
      ) : (
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                {columns.map((column) => (
                  <TableCell key={column.key}>
                    {column.sortable === false ? column.label : (
                      <TableSortLabel
                        active={sort.key === column.key}
                        direction={sort.key === column.key ? sort.direction : 'asc'}
                        onClick={() => toggleSort(column.key)}
                      >
                        {column.label}
                      </TableSortLabel>
                    )}
                  </TableCell>
                ))}
              </TableRow>
            </TableHead>
            <TableBody>
              {visibleRows.map((row) => (
                <TableRow hover key={getRowId(row)}>
                  {columns.map((column) => (
                    <TableCell key={column.key}>
                      {column.render ? column.render(row) : row[column.key] ?? '—'}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Paper>
  );
}
