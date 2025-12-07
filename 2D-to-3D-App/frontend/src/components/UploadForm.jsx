import React, { useState } from 'react'
import axios from 'axios'

export default function UploadForm({ setModelUrl }){
  const [file, setFile] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  async function handleSubmit(e){
    e.preventDefault()
    if(!file) return
    setLoading(true)
    setError(null)
    const fd = new FormData()
    fd.append('file', file)
    try{
      const resp = await axios.post('http://localhost:5000/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' }
      })
      const { filename } = resp.data
      const fullUrl = `http://localhost:5000/models/${filename}`
      setModelUrl(fullUrl)
    }catch(err){
      setError(err?.response?.data?.error || err.message)
    }finally{ setLoading(false) }
  }

  return (
    <form onSubmit={handleSubmit}>
      <input type="file" accept="image/*" onChange={e=>setFile(e.target.files[0])} />
      <div style={{marginTop:8}}>
        <button type="submit" disabled={loading}>{loading? 'Uploading...' : 'Upload & Generate'}</button>
      </div>
      {error && <div style={{color:'red',marginTop:8}}>{error}</div>}
    </form>
  )
}
