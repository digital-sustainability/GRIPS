import { useState, useEffect, useLayoutEffect, useRef, useCallback } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Box, Stack, Snackbar, Alert, Typography } from '@mui/material';
import ChevronLeftIcon from '@mui/icons-material/ChevronLeft';
import ChevronRightIcon from '@mui/icons-material/ChevronRight';
import PlayArrowIcon from '@mui/icons-material/PlayArrow';
import AssessmentOutlinedIcon from '@mui/icons-material/AssessmentOutlined';
import RestartAltIcon from '@mui/icons-material/RestartAlt';
import SaveOutlinedIcon from '@mui/icons-material/SaveOutlined';

import AppButton from '../components/AppButton';
import { Group, Panel, usePanelRef } from 'react-resizable-panels';
import ResizeHandle from '../components/generatecriteria/ResizeHandle';
import Layout from '../components/Layout';
import PageHeader from '../components/PageHeader';
import ConfigurationCard from '../components/generatecriteria/ConfigurationCard';
import TemplateManager from '../components/generatecriteria/TemplateManager';
import FileUploader from '../components/generatecriteria/FileUploader';
import EditTemplateDialog from '../components/generatecriteria/EditTemplateDialog';
import CreateTemplateDialog from '../components/generatecriteria/CreateTemplateDialog';
import DeleteTemplateDialog from '../components/generatecriteria/DeleteTemplateDialog';
import GeneratedCriteriaTable from '../components/generatecriteria/GeneratedCriteriaTable';
import MonitorCard from '../components/generatecriteria/MonitorCard';
import { useAuth } from '../context/useAuth';
import { useServices } from '../hooks/useServices';
import { useTemplates } from '../hooks/generatecriteria/useTemplates.js';
import { useAnalysisStream } from '../hooks/generatecriteria/useAnalysisStream.js';
import { useConfigSchema } from '../hooks/generatecriteria/useConfigSchema.js';
import { useOpenRouterModels } from '../hooks/generatecriteria/useOpenRouterModels.js';

const COLLAPSE_THRESHOLD = 150;

const collapsedLabelSx = {
  writingMode: 'vertical-rl',
  textOrientation: 'mixed',
  letterSpacing: '0.08em',
  fontWeight: 600,
  textTransform: 'uppercase',
  color: 'text.secondary',
  fontSize: '0.6875rem',
};

function useResizeExpand(deps) {
  const [expanded, setExpanded] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        setExpanded(entry.contentRect.width > COLLAPSE_THRESHOLD);
      }
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps

  return [expanded, ref];
}

function CollapsiblePanel({ expanded, contentRef, label, side = 'left', onExpand, children }) {
  const ArrowIcon = side === 'left' ? ChevronRightIcon : ChevronLeftIcon;

  return (
    <Box
      ref={contentRef}
      sx={{ height: '100%', overflow: 'hidden', display: 'flex', flexDirection: 'column', bgcolor: 'background.default' }}
    >
      {expanded ? (
        <Box sx={{ p: 1.0, overflow: 'auto', flex: 1 }}>{children}</Box>
      ) : (
        <Box
          onClick={onExpand}
          sx={{
            height: '100%',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'flex-start',
            pt: 2,
            gap: 1,
            userSelect: 'none',
            cursor: 'pointer',
            bgcolor: 'background.paper',
            borderRight: side === 'left' ? 1 : 0,
            borderLeft: side === 'right' ? 1 : 0,
            borderColor: 'divider',
            transition: 'background-color 0.15s',
            '&:hover': { bgcolor: 'action.hover' },
          }}
        >
          <ArrowIcon sx={{ color: 'text.secondary', fontSize: 16 }} />
          <Typography sx={collapsedLabelSx}>{label}</Typography>
        </Box>
      )}
    </Box>
  );
}

const FORM_DEFAULTS = { sector: '', apiKey: '', analysisName: '', advancedSettings: {}, referenceUrls: [''], uploadFiles: [] };
const ANALYSIS_DEFAULTS = { editingId: null, loadedId: null, status: null };

function GenerateCriteria() {
  const { user, getValidAccessToken } = useAuth();
  const { analysis: analysisService, sector: sectorService, generatedCriteria: generatedCriteriaService } = useServices();
  const location = useLocation();
  const navigate = useNavigate();

  // ── Form state ─────────────────────────────────────────────
  const [formInput, setFormInput] = useState(FORM_DEFAULTS);
  const { sector, apiKey, analysisName, advancedSettings, referenceUrls, uploadFiles } = formInput;
  const setSector       = useCallback((v) => setFormInput(prev => ({ ...prev, sector: v })), []);
  const setApiKey       = useCallback((v) => setFormInput(prev => ({ ...prev, apiKey: v })), []);
  const setAnalysisName = useCallback((v) => setFormInput(prev => ({ ...prev, analysisName: v })), []);
  const setAdvancedSettings = useCallback((updater) => setFormInput(prev => ({
    ...prev,
    advancedSettings: typeof updater === 'function' ? updater(prev.advancedSettings) : updater,
  })), []);
  const setReferenceUrls = useCallback((updater) => setFormInput(prev => ({
    ...prev,
    referenceUrls: typeof updater === 'function' ? updater(prev.referenceUrls) : updater,
  })), []);
  const setUploadFiles = useCallback((updater) => setFormInput(prev => ({
    ...prev,
    uploadFiles: typeof updater === 'function' ? updater(prev.uploadFiles) : updater,
  })), []);

  // ── Analysis state ─────────────────────────────────────────
  const [currentAnalysis, setCurrentAnalysis] = useState(() => {
    const fromState = location.state?.editAnalysisId;
    const fromStorage = sessionStorage.getItem('lastAnalysisId');
    const id = fromState ? Number(fromState) : (fromStorage ? Number(fromStorage) : null);
    return { ...ANALYSIS_DEFAULTS, editingId: id };
  });
  const { editingId: editingAnalysisId, loadedId: loadedAnalysisId, status: analysisStatus } = currentAnalysis;
  const setEditingAnalysisId = useCallback((v) => setCurrentAnalysis(prev => ({ ...prev, editingId: v })), []);
  const setAnalysisStatus    = useCallback((v) => setCurrentAnalysis(prev => ({ ...prev, status: v })), []);

  const { models: openRouterModels, loading: openRouterModelsLoading } = useOpenRouterModels();

  const [sectors, setSectors] = useState([]);
  const [sectorsLoading, setSectorsLoading] = useState(true);
  const { schema: configSchema, loading: configSchemaLoading } = useConfigSchema();

  const [defaultCreateForAll, setDefaultCreateForAll] = useState(false);
  const [criteriaExpanded, setCriteriaExpanded] = useState(false);
  const [criteriaRefreshKey, setCriteriaRefreshKey] = useState(0);
  const [startLoading, setStartLoading] = useState(false);
  const [cancelLoading, setCancelLoading] = useState(false);
  const [updateLoading, setUpdateLoading] = useState(false);
  const isRunning = analysisStatus === 'running' || startLoading;

  const [actionError, setActionError] = useState(null);
  const [persistedTokenUsage, setPersistedTokenUsage] = useState(null);
  const [streamReconnectNonce, setStreamReconnectNonce] = useState(0);

  const [configExpanded, configRef]   = useResizeExpand([loadedAnalysisId, criteriaExpanded]);
  const [monitorExpanded, monitorRef] = useResizeExpand([loadedAnalysisId, criteriaExpanded]);
  const configPanelRef  = usePanelRef();
  const monitorPanelRef = usePanelRef();
  const savedScrollY = useRef(null);
  const MIN_EXPAND_SIZE = '22%';

  const {
    templates, templatesLoading,
    selectedId, setSelectedId, selectedTemplate,
    activeModal, setActiveModal, closeModal,
    handleSaveEdit, handleConfirmCreate, handleConfirmDelete,
    saveLoading, createLoading, deleteLoading,
    snackbar, closeSnackbar,
    refresh,
  } = useTemplates();

  const { events: streamEvents, streamStatus, tokenUsage } = useAnalysisStream(
    loadedAnalysisId,
    analysisStatus === 'running',
    getValidAccessToken,
    streamReconnectNonce,
  );

  useLayoutEffect(() => {
    if (savedScrollY.current !== null) {
      window.scrollTo({ top: savedScrollY.current, behavior: 'instant' });
      savedScrollY.current = null;
    }
  });

  const handleAdvancedSettingChange = (key, value) => {
    savedScrollY.current = window.scrollY;
    setAdvancedSettings((prev) => {
      const next = { ...prev, [key]: value };
      // When a boolean is turned off, reset all params whose show_when requires it to be true.
      const changedParam = (configSchema || []).find((p) => p.key === key);
      if (changedParam?.type === 'boolean' && (value === false || value === 'false')) {
        for (const param of (configSchema || [])) {
          if (!param.show_when) continue;
          const conditions = Array.isArray(param.show_when) ? param.show_when : [param.show_when];
          const dependsOnKey = conditions.some(
            (c) => c.key === key && (c.value === true || c.value === 'true'),
          );
          if (dependsOnKey && param.default !== undefined) next[param.key] = param.default;
        }
      }
      return next;
    });
  };

  const serializeOverrides = (settings) => {
    const result = {};
    const selectKeys  = new Set((configSchema || []).filter((p) => p.type === 'select').map((p) => p.key));
    const booleanKeys = new Set((configSchema || []).filter((p) => p.type === 'boolean').map((p) => p.key));
    for (const [key, raw] of Object.entries(settings)) {
      if (raw === '' || raw === null || raw === undefined) continue;
      if (booleanKeys.has(key)) result[key] = Boolean(raw);
      else if (selectKeys.has(key)) result[key] = raw;
      else {
        // Number() (not parseInt) so float overrides like 0.7 survive serialization
        const num = Number(raw);
        if (!Number.isNaN(num)) result[key] = num;
      }
    }
    return result;
  };

  const resetToNewAnalysis = () => {
    sessionStorage.removeItem('lastAnalysisId');
    setCurrentAnalysis(ANALYSIS_DEFAULTS);
    setFormInput({ ...FORM_DEFAULTS, sector: sectors[0]?.id || '' });
    setCriteriaExpanded(false);
    setSelectedId(templates[0]?.id || '');
    navigate(location.pathname, { replace: true, state: {} });
  };

  useEffect(() => {
    const fetchSectors = async () => {
      try {
        setSectorsLoading(true);
        const fetchedSectors = await sectorService.fetchSectors();
        setSectors(fetchedSectors);
        if (!editingAnalysisId && fetchedSectors.length > 0) setSector(fetchedSectors[0].id);
      } catch (err) {
        console.error('Error fetching sectors:', err);
        setActionError('Failed to load sectors. Please refresh the page.');
      } finally {
        setSectorsLoading(false);
      }
    };
    void fetchSectors();
    void refresh(!editingAnalysisId);
  }, [sectorService, editingAnalysisId, setSector, refresh]);

  useEffect(() => {
    if (!editingAnalysisId) return;
    let isActive = true;

    const loadAnalysis = async () => {
      try {
        const analysis = await analysisService.fetchAnalysis(editingAnalysisId);
        if (!isActive) return;
        const savedOverrides = analysis.input?.config?.overrides || {};
        setFormInput(prev => ({
          ...prev,
          analysisName: analysis.name || '',
          sector: analysis.input?.sector_id || '',
          advancedSettings: Object.fromEntries(Object.entries(savedOverrides).map(([k, v]) => [k, String(v)])),
        }));
        setSelectedId(analysis.input?.prompt_template_id || '');
        setCurrentAnalysis({ editingId: analysis.id, loadedId: analysis.id, status: analysis.status || null });
        setPersistedTokenUsage(analysis.active_output?.meta?.token_usage ?? null);
      } catch (err) {
        console.error('Failed to load analysis for editing', err);
        setActionError('Failed to load analysis details. The form may show default values.');
      }
    };

    void loadAnalysis();
    return () => { isActive = false; };
  }, [analysisService, editingAnalysisId, setSelectedId]);

  useEffect(() => {
    const s = location.state;
    if (!s) return;
    const { editAnalysisId, deleteTemplateId, openCreateModal, defaultCreateForAll: createForAll } = s;
    if (!editAnalysisId && !deleteTemplateId && !openCreateModal) return;
    if ((deleteTemplateId || openCreateModal) && templatesLoading) return;
    if (editAnalysisId) setEditingAnalysisId(editAnalysisId);
    if (deleteTemplateId && templates.find(t => t.id === deleteTemplateId)) {
      setSelectedId(deleteTemplateId);
      setActiveModal('delete');
    }
    if (openCreateModal) {
      setActiveModal('create');
      setDefaultCreateForAll(createForAll || false);
    }
    navigate(location.pathname, { replace: true, state: {} });
  }, [location.state, templates, templatesLoading, setSelectedId, setActiveModal, setEditingAnalysisId, navigate, location.pathname]);

  // Persist the active analysis so browser-refresh restores it
  useEffect(() => {
    if (editingAnalysisId) sessionStorage.setItem('lastAnalysisId', String(editingAnalysisId));
  }, [editingAnalysisId]);

  useEffect(() => {
    if (!loadedAnalysisId || analysisStatus !== 'running') return;

    if (streamStatus === 'complete') {
      setAnalysisStatus('completed');
      setCriteriaRefreshKey((prev) => prev + 1);
      return;
    }
    if (streamStatus === 'cancelled') {
      setAnalysisStatus('cancelled');
      return;
    }
    if (streamStatus === 'error') {
      let cancelled = false;
      let retryTimer = null;
      analysisService.fetchAnalysis(loadedAnalysisId)
        .then((analysis) => {
          if (cancelled) return;
          if (analysis.status === 'completed') {
            setAnalysisStatus('completed');
            setCriteriaRefreshKey((prev) => prev + 1);
          } else if (analysis.status === 'failed' || analysis.status === 'cancelled') {
            setAnalysisStatus(analysis.status);
          } else {
            // Still running — the stream died (network blip or expired SSE token).
            // Reconnect after a short delay; the hook fetches a fresh token.
            retryTimer = setTimeout(() => setStreamReconnectNonce((n) => n + 1), 3000);
          }
        })
        .catch((err) => {
          console.error('Stream-error fallback fetch failed', err);
          setAnalysisStatus('failed');
          setActionError('Analysis failed and its status could not be retrieved. Please refresh.');
        });
      return () => {
        cancelled = true;
        if (retryTimer) clearTimeout(retryTimer);
      };
    }
  }, [loadedAnalysisId, analysisStatus, streamStatus, analysisService, setAnalysisStatus]);

  const handleStartAnalysis = async () => {
    try {
      setStartLoading(true);
      const formData = new FormData();
      formData.append('prompt_template_id', selectedId || '');
      if (analysisName) formData.append('name', analysisName);
      if (sector) formData.append('sector_id', sector);
      formData.append('config', JSON.stringify({ apiKeyProvided: Boolean(apiKey), overrides: serializeOverrides(advancedSettings) }));
      uploadFiles.forEach((file) => formData.append('files', file));

      let result;
      if (editingAnalysisId) {
        result = await analysisService.rerunAnalysis(editingAnalysisId, formData);
      } else {
        result = await generatedCriteriaService.startAnalysis(formData);
      }

      setCurrentAnalysis({ editingId: result.analysis?.id || null, loadedId: result.analysis?.id || null, status: result.analysis?.status || null });
      setPersistedTokenUsage(null); // don't show the previous run's token usage during a new run
      setCriteriaRefreshKey((prev) => prev + 1);
    } catch (err) {
      console.error('Failed to start analysis', err);
      setActionError(err.message || 'Failed to start analysis. Please try again.');
    } finally {
      setStartLoading(false);
    }
  };

  const handleCancelAnalysis = async () => {
    if (!loadedAnalysisId) return;
    try {
      setCancelLoading(true);
      await analysisService.cancelAnalysis(loadedAnalysisId);
    } catch (err) {
      console.error('Failed to cancel analysis', err);
      setActionError(err.message || 'Failed to cancel analysis.');
    } finally {
      setCancelLoading(false);
    }
  };

  const handleUpdateAnalysis = async () => {
    if (!loadedAnalysisId) return;
    try {
      setUpdateLoading(true);
      await analysisService.updateAnalysis(loadedAnalysisId, {
        name: analysisName || null,
        sector_id: sector || null,
        prompt_template_id: selectedId || null,
        config: { apiKeyProvided: Boolean(apiKey), overrides: serializeOverrides(advancedSettings) },
      });
    } catch (err) {
      console.error('Failed to update analysis', err);
      setActionError(err.message || 'Failed to update analysis.');
    } finally {
      setUpdateLoading(false);
    }
  };

  const configCard = (
    <ConfigurationCard
      sector={sector} setSector={setSector}
      sectors={sectors} sectorsLoading={sectorsLoading}
      apiKey={apiKey} setApiKey={setApiKey}
      analysisName={analysisName} setAnalysisName={setAnalysisName}
      configSchema={configSchema}
      configSchemaLoading={configSchemaLoading}
      advancedSettings={advancedSettings}
      onAdvancedSettingChange={handleAdvancedSettingChange}
      selectOptions={{ coordinator_model: openRouterModels, checker_model: openRouterModels }}
      selectLoading={{ coordinator_model: openRouterModelsLoading, checker_model: openRouterModelsLoading }}
      disabled={isRunning}
      templateTabContent={loadedAnalysisId ? (
        <TemplateManager
          flat
          promptTemplate={selectedId}
          setPromptTemplate={setSelectedId}
          promptTemplates={templates}
          templatesLoading={templatesLoading}
          onNewClick={() => setActiveModal('create')}
          onEditClick={() => setActiveModal('edit')}
          onDeleteClick={() => setActiveModal('delete')}
          disabled={isRunning}
        />
      ) : undefined}
      referenceTabContent={loadedAnalysisId ? (
        <FileUploader
          flat
          urls={referenceUrls}
          onUrlsChange={setReferenceUrls}
          files={uploadFiles}
          onFilesChange={setUploadFiles}
          disabled={isRunning}
        />
      ) : undefined}
    />
  );

  const templateAndFilesContent = (expanded = false) => (
    <Stack spacing={1.5}>
      <TemplateManager
        promptTemplate={selectedId}
        setPromptTemplate={setSelectedId}
        promptTemplates={templates}
        templatesLoading={templatesLoading}
        onNewClick={() => setActiveModal('create')}
        onEditClick={() => setActiveModal('edit')}
        onDeleteClick={() => setActiveModal('delete')}
        disabled={isRunning}
        defaultExpanded={expanded}
      />
      <FileUploader
        urls={referenceUrls}
        onUrlsChange={setReferenceUrls}
        files={uploadFiles}
        onFilesChange={setUploadFiles}
        disabled={isRunning}
        defaultExpanded={expanded}
      />
    </Stack>
  );

  const headerActions = (
    <Stack direction="row" spacing={1}>
      {loadedAnalysisId && (
        <AppButton
          variant="outlined"
          size="small"
          startIcon={<RestartAltIcon fontSize="small" />}
          onClick={resetToNewAnalysis}
        >
          New
        </AppButton>
      )}
      {loadedAnalysisId && (
        <AppButton
          variant="outlined"
          color="primary"
          size="small"
          startIcon={<SaveOutlinedIcon fontSize="small" />}
          onClick={handleUpdateAnalysis}
          disabled={updateLoading || isRunning}
        >
          {updateLoading ? 'Saving…' : 'Save'}
        </AppButton>
      )}
      {loadedAnalysisId && (
        <AppButton
          variant="outlined"
          color="secondary"
          size="small"
          startIcon={<AssessmentOutlinedIcon fontSize="small" />}
          onClick={() => navigate(`/evaluation?analysisId=${loadedAnalysisId}`)}
        >
          Evaluate
        </AppButton>
      )}
      <AppButton
        variant="contained"
        color="primary"
        size="small"
        startIcon={<PlayArrowIcon fontSize="small" />}
        onClick={handleStartAnalysis}
        disabled={isRunning}
      >
        {startLoading ? 'Starting…' : (loadedAnalysisId ? 'Rerun analysis' : 'Start analysis')}
      </AppButton>
    </Stack>
  );

  const leftPanelContent = configCard;

  const criteriaContent = (
    <GeneratedCriteriaTable
      expanded={criteriaExpanded}
      onToggleExpand={() => setCriteriaExpanded((prev) => !prev)}
      refreshKey={criteriaRefreshKey}
      analysisId={loadedAnalysisId}
      analysisStatus={analysisStatus}
    />
  );

  const monitorContent = (
    <MonitorCard
      events={streamEvents}
      streamStatus={streamStatus}
      tokenUsage={tokenUsage ?? persistedTokenUsage}
      onCancel={handleCancelAnalysis}
      cancelLoading={cancelLoading}
    />
  );

  const renderPanels = () => {
    if (criteriaExpanded) {
      return (
        <Group orientation="horizontal">
          <Panel defaultSize="100%">
            <Box sx={{ p: 1.5, overflow: 'auto', height: '100%' }}>{criteriaContent}</Box>
          </Panel>
        </Group>
      );
    }

    if (!loadedAnalysisId) {
      return (
        <Group orientation="horizontal">
          <Panel defaultSize="50%" minSize="20%" maxSize="70%">
            <Box sx={{ p: 1.5, overflow: 'auto', height: '100%' }}>
              <Stack spacing={1.5}>{configCard}</Stack>
            </Box>
          </Panel>
          <ResizeHandle />
          <Panel defaultSize="50%" minSize="20%">
            <Box sx={{ p: 1.5, overflow: 'auto', height: '100%' }}>{templateAndFilesContent(true)}</Box>
          </Panel>
        </Group>
      );
    }

    return (
      <Group orientation="horizontal">
        <Panel panelRef={configPanelRef} defaultSize="3%" minSize="2%" maxSize="40%">
          <CollapsiblePanel
            expanded={configExpanded}
            contentRef={configRef}
            label="Configuration"
            onExpand={() => configPanelRef.current?.resize(MIN_EXPAND_SIZE)}
          >
            {leftPanelContent}
          </CollapsiblePanel>
        </Panel>
        <ResizeHandle />
        <Panel defaultSize="94%" minSize="30%">
          <Box sx={{ p: 1.0, overflow: 'auto', height: '100%' }}>{criteriaContent}</Box>
        </Panel>
        <ResizeHandle />
        <Panel panelRef={monitorPanelRef} defaultSize="3%" minSize="2%" maxSize="50%">
          <CollapsiblePanel
            expanded={monitorExpanded}
            contentRef={monitorRef}
            label="Monitor"
            side="right"
            onExpand={() => monitorPanelRef.current?.resize(MIN_EXPAND_SIZE)}
          >
            {monitorContent}
          </CollapsiblePanel>
        </Panel>
      </Group>
    );
  };

  return (
    <Layout title="GRIPS">
      <Box sx={{ display: 'flex', flexDirection: 'column', flex: 1, minWidth: 0 }}>
        <PageHeader
          breadcrumb={[
            'Workspace',
            'Analyses',
            loadedAnalysisId ? (analysisName || `Analysis #${loadedAnalysisId}`) : 'New analysis',
          ]}
          title="Generate criteria"
          subtitle="Configure the pipeline, run it, then review and curate the generated criteria rows."
          actions={headerActions}
        />
        <Box sx={{ flex: 1, minHeight: 0 }}>
          {renderPanels()}
        </Box>
      </Box>

      <EditTemplateDialog
        open={activeModal === 'edit'}
        template={selectedTemplate}
        loading={saveLoading}
        onClose={closeModal}
        onSave={handleSaveEdit}
        sector={sector}
        sectors={sectors}
      />
      <CreateTemplateDialog
        open={activeModal === 'create'}
        loading={createLoading}
        isAdmin={user?.is_admin}
        defaultCreateForAll={defaultCreateForAll}
        onClose={() => { setDefaultCreateForAll(false); closeModal(); }}
        onConfirm={handleConfirmCreate}
      />
      <DeleteTemplateDialog
        open={activeModal === 'delete'}
        template={selectedTemplate}
        loading={deleteLoading}
        isAdmin={user?.is_admin}
        onClose={closeModal}
        onConfirm={handleConfirmDelete}
      />

      <Snackbar
        open={snackbar.open}
        autoHideDuration={2000}
        onClose={closeSnackbar}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <Alert onClose={closeSnackbar} severity={snackbar.severity} variant="filled" sx={{ width: '100%' }}>
          {snackbar.message}
        </Alert>
      </Snackbar>

      <Snackbar
        open={Boolean(actionError)}
        autoHideDuration={5000}
        onClose={() => setActionError(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        <Alert onClose={() => setActionError(null)} severity="error" variant="filled" sx={{ width: '100%' }}>
          {actionError}
        </Alert>
      </Snackbar>
    </Layout>
  );
}

export default GenerateCriteria;
