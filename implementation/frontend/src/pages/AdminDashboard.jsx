import { useEffect, useState } from 'react';
import { Box, Stack, Tabs, Tab } from '@mui/material';
import { useNavigate } from 'react-router-dom';
import PersonAddOutlinedIcon from '@mui/icons-material/PersonAddOutlined';
import AddIcon from '@mui/icons-material/Add';
import Layout from '../components/Layout';
import PageHeader from '../components/PageHeader';
import AppButton from '../components/AppButton';
import UserListCard from '../components/admin/UserListCard';
import CreateUserCard from '../components/admin/CreateUserCard';
import EditUserCard from '../components/admin/EditUserCard';
import GlobalTemplatesCard from '../components/admin/GlobalTemplatesCard';
import SectorManagementCard from '../components/admin/SectorManagementCard';
import { useUsers } from '../hooks/admin/useUsers.js';
import { useGlobalTemplates } from '../hooks/admin/useGlobalTemplates.js';

const TAB_USERS     = 'users';
const TAB_TEMPLATES = 'templates';
const TAB_SECTORS   = 'sectors';

function AdminDashboard() {
  const navigate = useNavigate();

  const {
    users, usersLoading, usersError,
    fetchUsers,
    createForm, createLoading, createError, createSuccess,
    handleCreateFormChange, handleCreateUser,
    editingUser, editForm, editLoading, editError, editSuccess,
    handleEditOpen, handleEditClose, handleEditFormChange, handleUpdateUser,
    deleteError, handleDeleteUser,
  } = useUsers();

  const {
    templates: globalTemplates,
    loading: templatesLoading,
    error: templatesError,
    fetchTemplates: fetchGlobalTemplates,
  } = useGlobalTemplates();

  const [createExpanded, setCreateExpanded] = useState(false);
  const [tab, setTab] = useState(TAB_USERS);
  const activeTab = editingUser ? TAB_USERS : tab;

  useEffect(() => {
    void fetchUsers();
    void fetchGlobalTemplates();
  }, [fetchUsers, fetchGlobalTemplates]);

  const handleDeleteTemplate = (template) => {
    navigate('/generate-criteria', { state: { deleteTemplateId: template.id } });
  };

  const handleNewTemplate = () => {
    navigate('/generate-criteria', { state: { openCreateModal: true, defaultCreateForAll: true } });
  };

  const headerActions = (
    <>
      {activeTab === TAB_USERS && (
        <AppButton
          variant="contained" color="primary" size="small"
          startIcon={<PersonAddOutlinedIcon fontSize="small" />}
          onClick={() => setCreateExpanded(true)}
        >
          New user
        </AppButton>
      )}
      {activeTab === TAB_TEMPLATES && (
        <AppButton
          variant="contained" color="primary" size="small"
          startIcon={<AddIcon fontSize="small" />}
          onClick={handleNewTemplate}
        >
          New template
        </AppButton>
      )}
    </>
  );

  return (
    <Layout title="GRIPS">
      <Box sx={{ display: 'flex', flexDirection: 'column', flex: 1, minWidth: 0 }}>
        <PageHeader
          breadcrumb={['Workspace', 'Admin']}
          title="Administration"
          subtitle="Manage users, global prompt templates, and sector ground-truth documents."
          actions={headerActions}
        />

        {/* Tab bar */}
        <Box sx={{ bgcolor: 'background.paper', borderBottom: 1, borderColor: 'divider', px: { xs: 2, md: 3 } }}>
          <Tabs value={activeTab} onChange={(_, v) => setTab(v)}>
            <Tab value={TAB_USERS}     label={`Users (${users.length})`} />
            <Tab value={TAB_TEMPLATES} label={`Templates (${globalTemplates.length})`} />
            <Tab value={TAB_SECTORS}   label="Sectors" />
          </Tabs>
        </Box>

        <Box sx={{ px: { xs: 2, md: 3 }, py: 3 }}>
          {activeTab === TAB_USERS && (
            <Stack spacing={2}>
              <UserListCard
                users={users}
                usersLoading={usersLoading}
                usersError={usersError}
                deleteError={deleteError}
                editingUserId={editingUser?.id}
                onRefresh={fetchUsers}
                onEdit={handleEditOpen}
                onDelete={handleDeleteUser}
              />

              <EditUserCard
                user={editingUser}
                form={editForm}
                loading={editLoading}
                error={editError}
                success={editSuccess}
                onFormChange={handleEditFormChange}
                onSubmit={handleUpdateUser}
                onClose={handleEditClose}
              />

              <CreateUserCard
                form={createForm}
                loading={createLoading}
                error={createError}
                success={createSuccess}
                onFormChange={handleCreateFormChange}
                onSubmit={handleCreateUser}
                expanded={createExpanded}
                onToggle={() => setCreateExpanded((prev) => !prev)}
              />
            </Stack>
          )}

          {activeTab === TAB_TEMPLATES && (
            <GlobalTemplatesCard
              templates={globalTemplates}
              loading={templatesLoading}
              error={templatesError}
              onRefresh={fetchGlobalTemplates}
              onAddNewTemplate={handleNewTemplate}
              onDelete={handleDeleteTemplate}
            />
          )}

          {activeTab === TAB_SECTORS && (
            <SectorManagementCard />
          )}
        </Box>
      </Box>
    </Layout>
  );
}

export default AdminDashboard;
