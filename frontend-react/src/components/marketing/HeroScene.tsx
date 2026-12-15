import { useEffect, useRef, useState } from 'react';

/** Single WebGL scene used by the marketing hero. Three.js loads lazily. */
export function HeroScene() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce || window.innerWidth <= 900 || !canvasRef.current) return;

    let disposed = false;
    let frame = 0;
    let cleanup: (() => void) | null = null;

    const setup = async () => {
      const THREE = await import('three');
      if (disposed || !canvasRef.current) return;

      const canvas = canvasRef.current;
      const story = canvas.closest('[data-hero-story]') as HTMLElement | null;
      let visible = true;
      const visibility = new IntersectionObserver(([entry]) => {
        visible = entry.isIntersecting;
      }, { rootMargin: '140px' });
      visibility.observe(canvas);

      let renderer: import('three').WebGLRenderer;
      try {
        renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
      } catch {
        visibility.disconnect();
        return;
      }

      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.6));
      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(34, 1, 0.1, 100);
      camera.position.set(0, 0, 9.2);

      const group = new THREE.Group();
      const base = { x: 2.3, y: 0.1, scale: 0.74 };
      group.position.set(base.x, base.y, 0);

      const geometry = new THREE.TorusKnotGeometry(1.38, 0.39, 220, 36, 2, 3);
      const material = new THREE.MeshPhysicalMaterial({
        color: 0xf2ecdf,
        metalness: 0.28,
        roughness: 0.22,
        clearcoat: 0.9,
        clearcoatRoughness: 0.18,
        emissive: 0x3a352c,
        emissiveIntensity: 0.22,
      });
      const knot = new THREE.Mesh(geometry, material);
      knot.rotation.x = 0.42;
      knot.rotation.y = -0.3;
      group.add(knot);

      const shellGeometry = new THREE.TorusKnotGeometry(1.4, 0.41, 120, 18, 2, 3);
      const shellMaterial = new THREE.MeshBasicMaterial({ color: 0xece6da, wireframe: true, transparent: true, opacity: 0.07 });
      const shell = new THREE.Mesh(shellGeometry, shellMaterial);
      shell.rotation.copy(knot.rotation);
      group.add(shell);
      scene.add(group);

      const ringGeometry = new THREE.TorusGeometry(2.25, 0.008, 8, 180);
      const ringMaterial = new THREE.MeshBasicMaterial({ color: 0xece6da, transparent: true, opacity: 0.18 });
      const ring1 = new THREE.Mesh(ringGeometry, ringMaterial);
      ring1.rotation.x = 1.1;
      ring1.rotation.y = 0.3;
      group.add(ring1);
      const ring2 = new THREE.Mesh(ringGeometry, ringMaterial);
      ring2.rotation.x = 0.35;
      ring2.rotation.y = 1.15;
      group.add(ring2);

      const outerGeometry = new THREE.TorusGeometry(3.05, 0.006, 8, 200);
      const outerMaterial = new THREE.MeshBasicMaterial({ color: 0xece6da, transparent: true, opacity: 0 });
      const outer = new THREE.Mesh(outerGeometry, outerMaterial);
      outer.rotation.set(0.7, 0.4, 0.2);
      group.add(outer);

      const count = 320;
      const positions = new Float32Array(count * 3);
      for (let i = 0; i < count; i += 1) {
        const radius = 2.2 + Math.random() * 3.4;
        const a = Math.random() * Math.PI * 2;
        const b = Math.random() * Math.PI * 2;
        positions[i * 3] = Math.cos(a) * Math.cos(b) * radius + 2.1;
        positions[i * 3 + 1] = Math.sin(b) * radius * 0.8;
        positions[i * 3 + 2] = Math.sin(a) * Math.cos(b) * radius;
      }
      const dustGeometry = new THREE.BufferGeometry();
      dustGeometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
      const dustMaterial = new THREE.PointsMaterial({ color: 0xece6da, size: 0.012, transparent: true, opacity: 0.55 });
      const dust = new THREE.Points(dustGeometry, dustMaterial);
      scene.add(dust);

      scene.add(new THREE.AmbientLight(0xffffff, 0.55));
      const key = new THREE.DirectionalLight(0xfff6e4, 4.2);
      key.position.set(-4, 5, 6);
      scene.add(key);
      const fill = new THREE.DirectionalLight(0xffffff, 2.2);
      fill.position.set(5, 1, 5);
      scene.add(fill);
      const rim = new THREE.PointLight(0xbfd4ff, 3.2, 30);
      rim.position.set(4, -2, 4);
      scene.add(rim);
      const back = new THREE.PointLight(0xffe9c7, 2.4, 30);
      back.position.set(0, 3, -4);
      scene.add(back);

      const resize = () => {
        const width = canvas.clientWidth || window.innerWidth;
        const height = canvas.clientHeight || window.innerHeight;
        renderer.setSize(width, height, false);
        camera.aspect = width / Math.max(height, 1);
        camera.updateProjectionMatrix();
        if (window.innerWidth < 900) {
          base.x = 1.4;
          base.y = 0.95;
          base.scale = 0.44;
        } else {
          base.x = 2.3;
          base.y = 0.1;
          base.scale = 0.74;
        }
      };
      resize();
      window.addEventListener('resize', resize);

      let tx = 0;
      let ty = 0;
      const onPointer = (event: PointerEvent) => {
        tx = (event.clientX / window.innerWidth - 0.5) * 2;
        ty = (event.clientY / window.innerHeight - 0.5) * 2;
      };
      window.addEventListener('pointermove', onPointer, { passive: true });

      let mx = 0;
      let my = 0;
      const clock = new THREE.Clock();
      setReady(true);

      const animate = () => {
        frame = requestAnimationFrame(animate);
        if (!visible || document.visibilityState === 'hidden') return;
        const time = clock.getElapsedTime();
        const mobile = window.innerWidth < 900;
        const scrollable = Math.max(1, (story?.offsetHeight || window.innerHeight) - window.innerHeight);
        const progress = mobile || !story ? 0 : Math.min(1, Math.max(0, (window.scrollY - story.offsetTop) / scrollable));
        mx += (tx - mx) * 0.04;
        my += (ty - my) * 0.04;
        camera.position.z = 9.2 - progress * 1.25;
        group.rotation.y = time * 0.18 + mx * 0.32 + progress * 2.35;
        group.rotation.x = my * 0.22 + progress * 0.6;
        group.rotation.z = progress * 0.42;
        group.position.x = base.x + mx * 0.08 - progress * 0.12;
        group.position.y = base.y + Math.sin(time * 0.7) * 0.06 + progress * 0.62;
        group.scale.setScalar(base.scale * (1 + Math.sin(progress * Math.PI) * 0.16 - Math.max(0, progress - 0.85) * 0.26));
        ring1.rotation.x = 1.1 + Math.sin(time * 0.2) * 0.14 + progress * 0.55;
        ring2.rotation.y = 1.15 + Math.cos(time * 0.16) * 0.16 + progress * 0.8;
        ringMaterial.opacity = 0.18 + progress * 0.13;
        outer.rotation.z = -time * 0.045;
        outer.rotation.x = 0.7 + progress * 0.7;
        outer.scale.setScalar(0.92 + progress * 0.3);
        outerMaterial.opacity = Math.max(0, progress - 0.18) * 0.34;
        dust.rotation.y = time * 0.015 + progress * 1.4;
        dustMaterial.opacity = 0.45 + progress * 0.32;
        renderer.render(scene, camera);
      };
      animate();

      cleanup = () => {
        cancelAnimationFrame(frame);
        visibility.disconnect();
        window.removeEventListener('resize', resize);
        window.removeEventListener('pointermove', onPointer);
        scene.traverse((object) => {
          const mesh = object as import('three').Mesh;
          if (mesh.geometry) mesh.geometry.dispose();
          if (Array.isArray(mesh.material)) mesh.material.forEach((m) => m.dispose());
          else if (mesh.material) mesh.material.dispose();
        });
        renderer.dispose();
      };
    };

    setup().catch(() => {
      /* Fallback stays visible. */
    });

    return () => {
      disposed = true;
      if (cleanup) cleanup();
    };
  }, []);

  return (
    <>
      <div className="hero-fallback" aria-hidden="true" style={ready ? { display: 'none' } : undefined} />
      <canvas ref={canvasRef} id="hero-canvas" aria-hidden="true" />
    </>
  );
}
