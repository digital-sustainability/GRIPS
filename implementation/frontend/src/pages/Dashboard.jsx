import { Box } from '@mui/material';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/useAuth';
import Layout from '../components/Layout';
import PageHeader from '../components/PageHeader';
import AppButton from '../components/AppButton';
import { useServices } from '../hooks/useServices';
import { useCallback, useEffect, useState } from 'react';
import WelcomeCard from '../components/dashboard/WelcomeCard';
import UserInfoCard from '../components/dashboard/UserInfoCard';
import QuickActionsCard from '../components/dashboard/QuickActionsCard';
import AutoAwesomeOutlinedIcon from '@mui/icons-material/AutoAwesomeOutlined';

function Dashboard() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const { analysis: analysisService } = useServices();
  const [analyses, setAnalyses] = useState([]);
  const [loadingAnalyses, setLoadingAnalyses] = useState(false);
  const [analysisError, setAnalysisError] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [duplicatingId, setDuplicatingId] = useState(null);
  const [totalCostUsd, setTotalCostUsd] = useState(null);

  const handleGenerateCriteria = () => {
    sessionStorage.removeItem('lastAnalysisId');
    navigate('/generate-criteria');
  };

  const loadAnalyses = useCallback(async () => {
    try {
      setLoadingAnalyses(true);
      setAnalysisError(null);
      const result = await analysisService.fetchAnalyses();
      setAnalyses(result);
    } catch (err) {
      setAnalysisError(err.message || 'Failed to load analyses');
    } finally {
      setLoadingAnalyses(false);
    }
  }, [analysisService]);

  const handleDeleteAnalysis = async (id) => {
    const analysis = analyses.find((a) => a.id === id);
    const label = analysis?.name || `analysis #${id}`;
    if (!window.confirm(`Delete "${label}"? This cannot be undone.`)) return;
    try {
      setDeletingId(id);
      await analysisService.deleteAnalysis(id);
      await loadAnalyses();
    } catch (err) {
      setAnalysisError(err.message || 'Failed to delete analysis');
    } finally {
      setDeletingId(null);
    }
  };

  const handleEditAnalysis = (id) => {
    navigate('/generate-criteria', { state: { editAnalysisId: id } });
  };

  const handleDuplicateAnalysis = async (id) => {
    try {
      setDuplicatingId(id);
      await analysisService.duplicateAnalysis(id);
      await loadAnalyses();
    } catch (err) {
      setAnalysisError(err.message || 'Failed to duplicate analysis');
    } finally {
      setDuplicatingId(null);
    }
  };

  useEffect(() => {
    void loadAnalyses();
    analysisService.fetchCostSummary().then(setTotalCostUsd).catch((err) => {
      console.error('[Dashboard] fetchCostSummary failed:', err);
    });
  }, [loadAnalyses, analysisService]);

  return (
    <Layout title="GRIPS">
      <Box sx={{ display: 'flex', flexDirection: 'column', flex: 1, minWidth: 0 }}>
        <PageHeader
          breadcrumb={['Workspace', 'Dashboard']}
          title="Dashboard"
          subtitle="Recent activity, quick access to the pipeline, and account details."
          actions={
            <AppButton
              variant="contained"
              color="primary"
              size="small"
              startIcon={<AutoAwesomeOutlinedIcon fontSize="small" />}
              onClick={handleGenerateCriteria}
            >
              New analysis
            </AppButton>
          }
        />

        <Box sx={{ px: { xs: 2, md: 3 }, py: 3 }}>
          <Box
            sx={{
              display: 'grid',
              gridTemplateColumns: { xs: '1fr', lg: '1fr 320px' },
              gap: 2,
            }}
          >
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, minWidth: 0 }}>
              <WelcomeCard username={user?.username} />
              <QuickActionsCard
                onGenerateCriteria={handleGenerateCriteria}
                loadingAnalyses={loadingAnalyses}
                analysisError={analysisError}
                analyses={analyses}
                onDeleteAnalysis={handleDeleteAnalysis}
                onEditAnalysis={handleEditAnalysis}
                onDuplicateAnalysis={handleDuplicateAnalysis}
                deletingId={deletingId}
                duplicatingId={duplicatingId}
              />
            </Box>
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
              <UserInfoCard user={user} totalCostUsd={totalCostUsd} />
            </Box>
          </Box>
        </Box>
      </Box>
    </Layout>
  );
}

export default Dashboard;
