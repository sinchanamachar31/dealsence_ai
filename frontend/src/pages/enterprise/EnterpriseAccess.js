import { useState } from 'react';
import { Alert, Button, Paper, Stack, TextField, Typography } from '@mui/material';
import { accountRequest } from '../../community/accounts';
import { apiPost } from '../../api/client';

const core = '/api/accounts/core/';

export async function logoutCore() {
  const {csrf} = await accountRequest(core+'csrf', {method:'POST'});
  await accountRequest(core+'logout', {method:'POST',csrf});
}

export default function EnterpriseAccess({account, reload, confirm}) {
  const [mode, setMode] = useState('login');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const register = mode === 'register';
  const pending = account?.status === 'pending';

  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    const form = event.currentTarget;
    const values = new FormData(form);
    setBusy(true);
    setError('');
    try {
      if (!account) {
        const username = values.get('username').trim().replace(/^@/, '');
        const password = values.get('password');
        if (!/^[a-z0-9._]{1,30}$/i.test(username)) throw new Error('Use 1–30 letters, numbers, periods or underscores.');
        if (register && (password.length < 12 || password.length > 128)) throw new Error('Use 12–128 characters for your password.');
        if (register && password !== values.get('confirmation')) throw new Error('Passwords do not match.');
        const result = await accountRequest(core+mode, {method:'POST',
          body:{username,password,...(register?{role:'enterprise'}:{})}});
        form.reset();
        if (result.role !== 'enterprise') {
          await logoutCore();
          throw new Error('Use an enterprise account for this workspace.');
        }
        confirm(register?'Account created. You are signed in.':'Signed in successfully.');
      } else if (mode === 'create') {
        const company_name=values.get('company').trim();
        const industry=values.get('industry').trim();
        if (!company_name || !industry) throw new Error('Enter your business name and industry.');
        await apiPost('/api/enterprise/enterprises',{company_name,industry});
        confirm('New business created.');
      } else if (mode==='existing' && !pending) {
        await apiPost('/api/enterprise/access-request',{});
        confirm('Your verification request was recorded.');
      }
      reload();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <Paper variant="outlined" sx={{p:3,borderRadius:3,background:'rgba(16,24,39,.8)'}}>
    <Stack component="form" onSubmit={submit} spacing={2} key={mode}>
      <Typography variant="h6">{account ? 'Business access' : 'Enterprise account'}</Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {!account ? <>
        <Stack direction="row" spacing={1}>
          {['login','register'].map(item=><Button key={item} type="button" disabled={busy}
            aria-pressed={mode===item} variant={mode===item?'outlined':'text'}
            onClick={()=>{setMode(item);setError('');}}>{item==='login'?'Sign In':'Register'}</Button>)}
        </Stack>
        <TextField required label="Username" name="username" autoComplete="username" inputProps={{maxLength:31}}/>
        <TextField required label="Password" name="password" type="password" autoComplete={register?'new-password':'current-password'}
          inputProps={{maxLength:128}} helperText={register?'Choose 12–128 characters.':''}/>
        {register && <TextField required label="Confirm password" name="confirmation" type="password" autoComplete="new-password"/>}
        <Button type="submit" disabled={busy} variant="contained">{register?'Register enterprise account':'Sign in to DealSense'}</Button>
      </> : <>
        <Typography sx={{overflowWrap:'anywhere'}}>Signed in as {account.username} · Account ID {account.account_id}</Typography>
        {pending ? <>
          <Alert severity="info">Ownership verification pending</Alert>
          <Typography>Give your operator your username, account ID and business name for independent verification. Keep your password private.</Typography>
          <Button type="button" variant="outlined" onClick={reload}>Check approval</Button>
        </> : <>
          <Stack direction={{xs:'column',sm:'row'}} spacing={1}>
            <Button type="button" disabled={busy} variant="outlined" onClick={()=>{setMode('existing');setError('');}}>Existing Business</Button>
            <Button type="button" disabled={busy} onClick={()=>{setMode('create');setError('');}}>New Business</Button>
          </Stack>
          {mode==='existing' && <>
            <Typography>Ownership verification</Typography>
            <Typography>Request a review for this account. A local operator will verify your authority and confirm the business with you before granting access. No business will be created.</Typography>
            <Button variant="contained" type="submit" disabled={busy}>Request verification</Button>
          </>}
          {mode==='create' && <>
            <Alert severity="warning">Only use this for a new business. For saved campaigns, choose Existing Business.</Alert>
            <TextField name="company" required label="Company name" inputProps={{maxLength:120}}/>
            <TextField name="industry" required label="Industry" inputProps={{maxLength:80}}/>
            <Button type="submit" disabled={busy} variant="contained">Create new business</Button>
          </>}
        </>}
      </>}
    </Stack>
  </Paper>;
}
