import React, { useEffect, useRef } from 'react'
import * as THREE from 'three'
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader'
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls'

export default function ModelViewer({ modelUrl }){
  const mountRef = useRef(null)
  const sceneRef = useRef({})

  useEffect(()=>{
    const mount = mountRef.current
    if(!mount) return

    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(45, mount.clientWidth / mount.clientHeight, 0.1, 1000)
    camera.position.set(0, 1.5, 3)

    const renderer = new THREE.WebGLRenderer({ antialias: true })
    renderer.setSize(mount.clientWidth, mount.clientHeight)
    renderer.setPixelRatio(window.devicePixelRatio)
    mount.appendChild(renderer.domElement)

    const ambient = new THREE.AmbientLight(0xffffff, 0.8)
    scene.add(ambient)
    const dir = new THREE.DirectionalLight(0xffffff, 0.6)
    dir.position.set(5,10,7.5)
    scene.add(dir)

    const controls = new OrbitControls(camera, renderer.domElement)
    controls.target.set(0,0.8,0)
    controls.update()

    let loadedModel = null
    const loader = new GLTFLoader()
    const objLoader = new OBJLoader()

    function animate(){
      requestAnimationFrame(animate)
      renderer.render(scene, camera)
    }
    animate()

    // handle resize
    function onResize(){
      camera.aspect = mount.clientWidth / mount.clientHeight
      camera.updateProjectionMatrix()
      renderer.setSize(mount.clientWidth, mount.clientHeight)
    }
    window.addEventListener('resize', onResize)

    sceneRef.current = { scene, camera, renderer, controls, loader }

    return ()=>{
      window.removeEventListener('resize', onResize)
      controls.dispose()
      renderer.dispose()
      if(renderer.domElement && renderer.domElement.parentNode) renderer.domElement.parentNode.removeChild(renderer.domElement)
    }
  }, [])

  useEffect(()=>{
    if(!modelUrl) return
    const { scene, loader } = sceneRef.current
    if(!scene) return

    // remove previous model
    while(scene.children.length > 0){
      const obj = scene.children[0]
      if(obj.isMesh){
        obj.geometry?.dispose()
        obj.material?.dispose()
      }
      scene.remove(obj)
    }

    const lower = modelUrl.toLowerCase()
    if(lower.endsWith('.glb') || lower.endsWith('.gltf')){
      loader.load(modelUrl, gltf=>{
        const model = gltf.scene || gltf.scenes[0]
        model.position.set(0,0,0)
        scene.add(model)
      }, undefined, err=>{
        console.error('GLTF load error', err)
      })
    }else if(lower.endsWith('.obj')){
      objLoader.load(modelUrl, obj=>{
        // OBJ usually lacks materials; apply a basic material to meshes
        obj.traverse(child=>{
          if(child.isMesh){
            if(!child.material) child.material = new THREE.MeshStandardMaterial({color:0x999999})
          }
        })
        obj.position.set(0,0,0)
        scene.add(obj)
      }, undefined, err=>{
        console.error('OBJ load error', err)
      })
    }else{
      // fallback: try GLTF then OBJ
      loader.load(modelUrl, gltf=>{
        const model = gltf.scene || gltf.scenes[0]
        model.position.set(0,0,0)
        scene.add(model)
      }, undefined, ()=>{
        objLoader.load(modelUrl, obj=>{
          obj.position.set(0,0,0)
          scene.add(obj)
        }, undefined, err=>{
          console.error('Fallback loaders failed', err)
        })
      })
    }

  }, [modelUrl])

  return (
    <div style={{width:'100%',height:'70vh'}} ref={mountRef}></div>
  )
}
