import { useState, useCallback, useMemo } from 'react';
import { useAuth } from '../../context/useAuth';
import AdminService from '../../services/adminService.js';

export function useUsers() {
  const { authFetch } = useAuth();
  const adminService = useMemo(() => new AdminService(authFetch), [authFetch]);

  const [users, setUsers] = useState([]);
  const [usersLoading, setUsersLoading] = useState(false);
  const [usersError, setUsersError] = useState('');

  const [createForm, setCreateForm] = useState({
    username: '', email: '', password: '', is_admin: false, is_active: true,
  });
  const [createLoading, setCreateLoading] = useState(false);
  const [createError, setCreateError] = useState('');
  const [createSuccess, setCreateSuccess] = useState('');

  const [editingUser, setEditingUser] = useState(null);
  const [editForm, setEditForm] = useState({
    username: '', email: '', password: '', is_admin: false, is_active: true,
  });
  const [editLoading, setEditLoading] = useState(false);
  const [editError, setEditError] = useState('');
  const [editSuccess, setEditSuccess] = useState('');

  const [deleteError, setDeleteError] = useState('');

  const fetchUsers = useCallback(async () => {
    setUsersLoading(true);
    setUsersError('');
    try {
      const fetchedUsers = await adminService.fetchUsers();
      setUsers(fetchedUsers);
    } catch (err) {
      setUsersError(err.message || 'Unable to connect to the server.');
    } finally {
      setUsersLoading(false);
    }
  }, [adminService]);

  const handleCreateFormChange = (e) => {
    const { name, value, type, checked } = e.target;
    setCreateForm((prev) => ({ ...prev, [name]: type === 'checkbox' ? checked : value }));
  };

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setCreateError('');
    setCreateSuccess('');
    setCreateLoading(true);
    try {
      const createdUser = await adminService.createUser(createForm);
      setCreateSuccess(`User "${createdUser.username}" created successfully.`);
      setCreateForm({ username: '', email: '', password: '', is_admin: false, is_active: true });
      await fetchUsers();
    } catch (err) {
      setCreateError(err.message || 'Unable to connect to the server.');
    } finally {
      setCreateLoading(false);
    }
  };

  const handleEditOpen = (user) => {
    setEditingUser(user);
    setEditForm({
      username: user.username,
      email: user.email,
      password: '',
      is_admin: user.is_admin,
      is_active: user.is_active,
    });
    setEditError('');
    setEditSuccess('');
  };

  const handleEditClose = () => {
    setEditingUser(null);
    setEditError('');
    setEditSuccess('');
  };

  const handleEditFormChange = (e) => {
    const { name, value, type, checked } = e.target;
    setEditForm((prev) => ({ ...prev, [name]: type === 'checkbox' ? checked : value }));
  };

  const handleUpdateUser = async (e) => {
    e.preventDefault();
    setEditError('');
    setEditSuccess('');
    setEditLoading(true);

    const payload = {
      username: editForm.username,
      email: editForm.email,
      is_admin: editForm.is_admin,
      is_active: editForm.is_active,
    };
    if (editForm.password) payload.password = editForm.password;

    try {
      const updatedUser = await adminService.updateUser(editingUser.id, payload);
      setEditSuccess(`User "${updatedUser.username}" updated successfully.`);
      await fetchUsers();
    } catch (err) {
      setEditError(err.message || 'Unable to connect to the server.');
    } finally {
      setEditLoading(false);
    }
  };

  const handleDeleteUser = async (user) => {
    if (!window.confirm(`Delete user "${user.username}"? This cannot be undone.`)) return;
    setDeleteError('');
    try {
      await adminService.deleteUser(user.id);
      if (editingUser?.id === user.id) setEditingUser(null);
      await fetchUsers();
    } catch (err) {
      setDeleteError(err.message || 'Unable to connect to the server.');
    }
  };

  return {
    users,
    usersLoading,
    usersError,
    fetchUsers,
    createForm,
    createLoading,
    createError,
    createSuccess,
    handleCreateFormChange,
    handleCreateUser,
    editingUser,
    editForm,
    editLoading,
    editError,
    editSuccess,
    handleEditOpen,
    handleEditClose,
    handleEditFormChange,
    handleUpdateUser,
    deleteError,
    handleDeleteUser,
  };
}
