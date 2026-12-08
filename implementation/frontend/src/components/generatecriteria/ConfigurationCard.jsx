import { useState } from 'react';
import {
  Card,
  CardContent,
  Typography,
  Stack,
  Select,
  MenuItem,
  FormControl,
  InputLabel,
  CircularProgress,
  TextField,
  Box,
  Tabs,
  Tab,
} from '@mui/material';
import ExpandMoreIcon from '@mui/icons-material/ExpandMore';
import AdvancedSettingsAccordion from './AdvancedSettingsAccordion';

const TAB_GENERAL  = 'general';
const TAB_ADVANCED = 'advanced';
const TAB_TEMPLATE = 'template';
const TAB_REFERENCE = 'reference';

function ConfigurationCard({
  sector,
  setSector,
  sectors,
  sectorsLoading,
  apiKey,
  setApiKey,
  analysisName,
  setAnalysisName,
  configSchema,
  configSchemaLoading,
  advancedSettings,
  onAdvancedSettingChange,
  selectOptions,
  selectLoading,
  disabled,
  templateTabContent,
  referenceTabContent,
}) {
  const [tab, setTab] = useState(TAB_GENERAL);

  const overrideCount = (configSchema || []).filter((p) => {
    const v = advancedSettings[p.key];
    if (v === undefined || v === null || v === '') return false;
    return String(v) !== String(p.default);
  }).length;

  return (
    <Card variant="outlined">
      <Box sx={{ px: 2, py: 1.25, borderBottom: 1, borderColor: 'divider' }}>
        <Typography variant="body2" sx={{ fontWeight: 600 }}>Configuration</Typography>
        <Typography variant="caption" sx={{ color: 'text.secondary', mt: 0.25 }}>
          Analysis name, sector, API key and pipeline overrides.
        </Typography>
      </Box>

      <Box sx={{ borderBottom: 1, borderColor: 'divider', px: 1 }}>
        <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable" scrollButtons="auto">
          <Tab value={TAB_GENERAL} label="General" />
          <Tab
            value={TAB_ADVANCED}
            label={overrideCount > 0 ? `Advanced · ${overrideCount}` : 'Advanced'}
          />
          {templateTabContent && <Tab value={TAB_TEMPLATE} label="Template" />}
          {referenceTabContent && <Tab value={TAB_REFERENCE} label="Reference" />}
        </Tabs>
      </Box>

      <CardContent sx={{ p: 2, '&:last-child': { pb: 2 } }}>
        {tab === TAB_GENERAL && (
          <Stack spacing={1.5}>
            <TextField
              fullWidth
              size="small"
              label="Analysis name"
              value={analysisName}
              onChange={(e) => setAnalysisName(e.target.value)}
              placeholder="e.g. Baugewerbe run"
              disabled={disabled}
            />
            <FormControl fullWidth size="small" disabled={sectorsLoading || disabled}>
              <InputLabel id="sector-select-label">Sector</InputLabel>
              <Select
                labelId="sector-select-label"
                id="sector-select"
                value={sector}
                label="Sector"
                onChange={(e) => setSector(e.target.value)}
                IconComponent={ExpandMoreIcon}
                startAdornment={sectorsLoading && <CircularProgress size={14} sx={{ mr: 1 }} />}
              >
                {sectors.map((sectorOption) => (
                  <MenuItem key={sectorOption.id} value={sectorOption.id}>
                    {sectorOption.name}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
            <TextField
              fullWidth
              size="small"
              label="API key"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Paste your OpenRouter key…"
              type="text"
              disabled={disabled}
            />
          </Stack>
        )}

        {tab === TAB_ADVANCED && (
          <AdvancedSettingsAccordion
            headless
            schema={configSchema}
            schemaLoading={configSchemaLoading}
            values={advancedSettings}
            onChange={onAdvancedSettingChange}
            selectOptions={selectOptions}
            selectLoading={selectLoading}
            disabled={disabled}
          />
        )}

        {tab === TAB_TEMPLATE && templateTabContent}
        {tab === TAB_REFERENCE && referenceTabContent}
      </CardContent>
    </Card>
  );
}

export default ConfigurationCard;
