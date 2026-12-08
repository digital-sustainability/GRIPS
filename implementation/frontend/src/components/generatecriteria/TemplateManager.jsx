import { useState } from 'react';
import {
  Box,
  Card,
  CardContent,
  Collapse,
  Typography,
  Stack,
  Select,
  MenuItem,
  FormControl,
  InputLabel,
  CircularProgress,
  IconButton,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import AppButton from '../AppButton';

function TemplateManagerContent({
  promptTemplate,
  setPromptTemplate,
  promptTemplates,
  templatesLoading,
  onNewClick,
  onEditClick,
  onDeleteClick,
  disabled,
}) {
  return (
    <Stack spacing={1.25}>
      <FormControl fullWidth size="small" disabled={templatesLoading || disabled}>
        <InputLabel id="prompt-template-label">Prompt template</InputLabel>
        <Select
          labelId="prompt-template-label"
          id="prompt-template-select"
          value={promptTemplate}
          label="Prompt template"
          onChange={(e) => setPromptTemplate(e.target.value)}
          startAdornment={templatesLoading && <CircularProgress size={14} sx={{ mr: 1 }} />}
        >
          {promptTemplates.map((template) => (
            <MenuItem key={template.id} value={template.id}>
              {template.name}
            </MenuItem>
          ))}
        </Select>
      </FormControl>

      <Stack direction="row" spacing={1}>
        <AppButton
          variant="outlined"
          size="small"
          sx={{ flex: 1 }}
          onClick={onNewClick}
          disabled={templatesLoading || disabled}
        >
          New
        </AppButton>
        <AppButton
          variant="outlined"
          size="small"
          color="secondary"
          sx={{ flex: 1 }}
          onClick={onEditClick}
          disabled={templatesLoading || !promptTemplate || disabled}
        >
          Edit
        </AppButton>
        <AppButton
          variant="outlined"
          size="small"
          color="error"
          sx={{ flex: 1 }}
          onClick={onDeleteClick}
          disabled={templatesLoading || !promptTemplate || disabled}
        >
          Delete
        </AppButton>
      </Stack>
    </Stack>
  );
}

function TemplateManager({
  promptTemplate,
  setPromptTemplate,
  promptTemplates,
  templatesLoading,
  onNewClick,
  onEditClick,
  onDeleteClick,
  disabled,
  defaultExpanded = false,
  flat = false,
}) {
  const [expanded, setExpanded] = useState(defaultExpanded);

  if (flat) {
    return (
      <TemplateManagerContent
        promptTemplate={promptTemplate}
        setPromptTemplate={setPromptTemplate}
        promptTemplates={promptTemplates}
        templatesLoading={templatesLoading}
        onNewClick={onNewClick}
        onEditClick={onEditClick}
        onDeleteClick={onDeleteClick}
        disabled={disabled}
      />
    );
  }

  return (
    <Card variant="outlined">
      <Box
        sx={{
          px: 2,
          py: 1.25,
          borderBottom: expanded ? 1 : 0,
          borderColor: 'divider',
          cursor: 'pointer',
          userSelect: 'none',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
        onClick={() => setExpanded((prev) => !prev)}
      >
        <Box>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>Prompt template</Typography>
          {!expanded && (
            <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>
              {promptTemplates.find((t) => t.id === promptTemplate)?.name || 'No template selected'}
            </Typography>
          )}
        </Box>
        <IconButton size="small" sx={{ pointerEvents: 'none' }}>
          <ExpandMoreIcon
            fontSize="small"
            sx={{ transition: 'transform 0.18s', transform: expanded ? 'rotate(180deg)' : 'rotate(0deg)' }}
          />
        </IconButton>
      </Box>
      <Collapse in={expanded}>
        <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }} onClick={(e) => e.stopPropagation()}>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1.75 }}>
            Pick which prompt template to use. Manage user templates below.
          </Typography>
          <TemplateManagerContent
            promptTemplate={promptTemplate}
            setPromptTemplate={setPromptTemplate}
            promptTemplates={promptTemplates}
            templatesLoading={templatesLoading}
            onNewClick={onNewClick}
            onEditClick={onEditClick}
            onDeleteClick={onDeleteClick}
            disabled={disabled}
          />
        </CardContent>
      </Collapse>
    </Card>
  );
}

export default TemplateManager;
