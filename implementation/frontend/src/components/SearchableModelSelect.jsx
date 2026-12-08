import { Autocomplete, TextField, CircularProgress } from '@mui/material';

/**
 * A searchable dropdown for model lists (e.g. OpenRouter models).
 *
 * Props:
 *   label       - field label
 *   value       - currently selected model id (string) or '' for none
 *   onChange    - (id: string) => void  — called with '' when cleared
 *   options     - [{ id: string, name: string }]
 *   loading     - show spinner while options are loading
 *   disabled
 *   size        - 'small' (default) | 'medium'
 *   placeholder - shown when nothing is selected (default: 'Default model')
 */
export default function SearchableModelSelect({
  label,
  value,
  onChange,
  options = [],
  loading = false,
  disabled = false,
  size = 'small',
  placeholder = 'Default model',
}) {
  const selected = options.find((o) => o.id === value) ?? null;

  return (
    <Autocomplete
      options={options}
      getOptionLabel={(opt) => opt.name || opt.id || ''}
      isOptionEqualToValue={(opt, val) => opt.id === val.id}
      value={selected}
      onChange={(_, newVal) => onChange(newVal ? newVal.id : '')}
      disabled={disabled || loading}
      size={size}
      clearOnEscape
      ListboxProps={{ style: { scrollbarWidth: 'none', msOverflowStyle: 'none' } }}
      componentsProps={{ paper: { sx: { '& ul::-webkit-scrollbar': { display: 'none' } } } }}
      renderInput={(params) => (
        <TextField
          {...params}
          label={label}
          placeholder={selected ? undefined : placeholder}
          slotProps={{
            input: {
              ...params.InputProps,
              endAdornment: (
                <>
                  {loading && <CircularProgress size={16} sx={{ mr: 1 }} />}
                  {params.InputProps.endAdornment}
                </>
              ),
            },
          }}
        />
      )}
    />
  );
}
