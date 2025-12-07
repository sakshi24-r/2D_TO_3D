import React, { useState } from 'react'
import UploadForm from './components/UploadForm'
import ModelViewer from './components/ModelViewer'

export default function App(){
  const [modelUrl, setModelUrl] = useState(null)

  return (
    <div className="container">
      <div className="panel">
        <h3>Upload Image</h3>
        <UploadForm setModelUrl={setModelUrl} />
      </div>
      <div className="panel">
        <h3>3D Preview</h3>
        <ModelViewer modelUrl={modelUrl} />
      </div>
    </div>
  )
}
