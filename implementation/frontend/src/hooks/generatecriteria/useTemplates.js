import { useState, useCallback, useMemo } from 'react';
import { useAuth } from '../../context/useAuth';
import TemplateService from '../../services/templateService.js';

export function useTemplates() {
  const { authFetch } = useAuth();
  const templateService = useMemo(() => new TemplateService(authFetch), [authFetch]);

  const [templates, setTemplates] = useState([]);
  const [templatesLoading, setTemplatesLoading] = useState(true);

  const [snackbar, setSnackbar] = useState({ open: false, message: '', severity: 'success' });
  const showSnackbar = (message, severity = 'success') =>
    setSnackbar({ open: true, message, severity });
  const closeSnackbar = (_, reason) => {
    if (reason === 'clickaway') return;
    setSnackbar(prev => ({ ...prev, open: false }));
  };

  const [activeModal, setActiveModal] = useState(null);
  const closeModal = () => setActiveModal(null);

  const [selectedId, setSelectedId] = useState('');

  const [saveLoading, setSaveLoading] = useState(false);
  const [createLoading, setCreateLoading] = useState(false);
  const [deleteLoading, setDeleteLoading] = useState(false);

  const refresh = useCallback(async (selectFirst = false) => {
    try {
      setTemplatesLoading(true);
      const data = await templateService.fetchTemplates();
      setTemplates(data);
      if (selectFirst && data.length > 0) setSelectedId(data[0].id);
    } catch (err) {
      console.error('Error fetching templates:', err);
      setSnackbar({ open: true, message: 'Failed to load templates', severity: 'error' });
    } finally {
      setTemplatesLoading(false);
    }
  }, [templateService]);

  const handleSaveEdit = async (text) => {
    const template = templates.find(t => t.id === selectedId);
    if (!template) return;
    try {
      setSaveLoading(true);
      const updated = await templateService.updateTemplate(template.id, text);
      setTemplates(prev => prev.map(t => t.id === updated.id ? updated : t));
      closeModal();
      showSnackbar('Template saved successfully');
    } catch (err) {
      console.error('Error saving template:', err);
      showSnackbar(`Failed to save template: ${err.message}`, 'error');
    } finally {
      setSaveLoading(false);
    }
  };

  const handleConfirmCreate = async ({ name, text, createForAll }) => {
    try {
      setCreateLoading(true);
      const created = createForAll
        ? await templateService.createTemplateForAll(name, text)
        : await templateService.createTemplate(name, text);
      await refresh();
      setSelectedId(created.id);
      closeModal();
      showSnackbar(createForAll ? 'Template created for all users successfully' : 'Template created successfully');
    } catch (err) {
      console.error('Error creating template:', err);
      showSnackbar(`Failed to create template: ${err.message}`, 'error');
    } finally {
      setCreateLoading(false);
    }
  };

  const handleConfirmDelete = async (deleteForAll) => {
    if (!selectedId) return;
    try {
      setDeleteLoading(true);
      if (deleteForAll) {
        await templateService.deleteTemplateForAll(selectedId);
      } else {
        await templateService.deleteTemplate(selectedId);
      }
      closeModal();
      await refresh(true);
      showSnackbar(deleteForAll ? 'Template deleted for all users successfully' : 'Template deleted successfully');
    } catch (err) {
      console.error('Error deleting template:', err);
      showSnackbar(`Failed to delete template: ${err.message}`, 'error');
    } finally {
      setDeleteLoading(false);
    }
  };

  const selectedTemplate = templates.find(t => t.id === selectedId) ?? null;

  return {
    templates,
    templatesLoading,
    selectedId,
    setSelectedId,
    selectedTemplate,
    activeModal,
    setActiveModal,
    closeModal,
    handleSaveEdit,
    handleConfirmCreate,
    handleConfirmDelete,
    saveLoading,
    createLoading,
    deleteLoading,
    snackbar,
    closeSnackbar,
    refresh,
  };
}
