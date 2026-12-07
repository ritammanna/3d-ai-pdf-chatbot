/**
 * Subtle Architectural 3D Spatial Canvas
 * Built with Three.js for restrained depth without visual noise.
 */

class SpatialScene {
  constructor(canvasId) {
    this.canvas = document.getElementById(canvasId);
    if (!this.canvas || typeof THREE === 'undefined') return;

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(
      55,
      window.innerWidth / window.innerHeight,
      0.1,
      1000
    );
    this.camera.position.z = window.innerWidth < 768 ? 34 : 28;

    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvas,
      alpha: true,
      antialias: true,
    });
    this.renderer.setSize(window.innerWidth, window.innerHeight);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));

    this.mouseX = 0;
    this.mouseY = 0;
    this.targetMouseX = 0;
    this.targetMouseY = 0;
    this.isQuerying = false;
    this.enabled = true;

    this.initGeometry();
    this.initParticles();
    this.addEventListeners();
    this.animate();
  }

  initGeometry() {
    this.coreGroup = new THREE.Group();
    this.coreGroup.position.set(window.innerWidth < 768 ? 0 : 4, 0, -4);

    // Subtle geometric lattice
    const outerGeo = new THREE.IcosahedronGeometry(5.8, 1);
    const outerMat = new THREE.MeshBasicMaterial({
      color: 0x6366f1,
      wireframe: true,
      transparent: true,
      opacity: 0.14,
    });
    this.coreMesh = new THREE.Mesh(outerGeo, outerMat);
    this.coreGroup.add(this.coreMesh);

    const innerGeo = new THREE.OctahedronGeometry(3.2, 0);
    const innerMat = new THREE.MeshBasicMaterial({
      color: 0x94a3b8,
      wireframe: true,
      transparent: true,
      opacity: 0.12,
    });
    this.innerMesh = new THREE.Mesh(innerGeo, innerMat);
    this.coreGroup.add(this.innerMesh);

    const ringGeo = new THREE.TorusGeometry(8.2, 0.025, 12, 96);
    const ringMat = new THREE.MeshBasicMaterial({
      color: 0x64748b,
      transparent: true,
      opacity: 0.18,
    });
    this.ring1 = new THREE.Mesh(ringGeo, ringMat);
    this.ring1.rotation.x = Math.PI / 3;
    this.coreGroup.add(this.ring1);

    this.scene.add(this.coreGroup);
  }

  initParticles() {
    const particleCount = window.innerWidth < 768 ? 220 : 420;
    const geometry = new THREE.BufferGeometry();
    const positions = new Float32Array(particleCount * 3);

    for (let i = 0; i < particleCount * 3; i += 3) {
      const radius = 12 + Math.random() * 24;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);

      positions[i] = radius * Math.sin(phi) * Math.cos(theta);
      positions[i + 1] = radius * Math.sin(phi) * Math.sin(theta);
      positions[i + 2] = radius * Math.cos(phi);
    }

    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));

    const material = new THREE.PointsMaterial({
      size: 0.11,
      color: 0x94a3b8,
      transparent: true,
      opacity: 0.35,
    });

    this.particles = new THREE.Points(geometry, material);
    this.scene.add(this.particles);
  }

  addEventListeners() {
    window.addEventListener('resize', () => {
      this.camera.aspect = window.innerWidth / window.innerHeight;
      this.camera.position.z = window.innerWidth < 768 ? 34 : 28;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(window.innerWidth, window.innerHeight);
      if (this.coreGroup) {
        this.coreGroup.position.x = window.innerWidth < 768 ? 0 : 4;
      }
    });

    window.addEventListener('mousemove', (e) => {
      this.targetMouseX = (e.clientX / window.innerWidth - 0.5) * 2;
      this.targetMouseY = (e.clientY / window.innerHeight - 0.5) * 2;
    });

    window.addEventListener(
      'touchmove',
      (e) => {
        if (e.touches && e.touches.length > 0) {
          this.targetMouseX = (e.touches[0].clientX / window.innerWidth - 0.5) * 1.4;
          this.targetMouseY = (e.touches[0].clientY / window.innerHeight - 0.5) * 1.4;
        }
      },
      { passive: true }
    );
  }

  setQueryingState(active) {
    this.isQuerying = active;
    if (this.coreMesh && this.coreMesh.material) {
      this.coreMesh.material.opacity = active ? 0.28 : 0.14;
    }
  }

  toggleEnabled() {
    this.enabled = !this.enabled;
    if (this.canvas) {
      this.canvas.classList.toggle('canvas-hidden', !this.enabled);
    }
    return this.enabled;
  }

  animate() {
    requestAnimationFrame(() => this.animate());
    if (!this.enabled) return;

    this.mouseX += (this.targetMouseX - this.mouseX) * 0.04;
    this.mouseY += (this.targetMouseY - this.mouseY) * 0.04;

    const speed = this.isQuerying ? 0.009 : 0.0022;

    if (this.coreGroup) {
      this.coreGroup.rotation.y += speed;
      this.coreGroup.rotation.x = this.mouseY * 0.22;
      this.coreGroup.position.x = (window.innerWidth < 768 ? 0 : 4) + this.mouseX * 1.2;
      this.coreGroup.position.y = -this.mouseY * 0.9;
      if (this.innerMesh) this.innerMesh.rotation.y -= speed * 1.4;
      if (this.ring1) this.ring1.rotation.z += 0.0025;
    }

    if (this.particles) {
      this.particles.rotation.y -= speed * 0.35;
    }

    this.renderer.render(this.scene, this.camera);
  }
}

window.hologramScene = null;
document.addEventListener('DOMContentLoaded', () => {
  window.hologramScene = new SpatialScene('three-canvas');
});
