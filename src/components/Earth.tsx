
import { useRef } from 'react';
import { useFrame, useLoader } from '@react-three/fiber';
import { TextureLoader, Mesh, BackSide, AdditiveBlending, DoubleSide, LinearMipmapLinearFilter, LinearFilter } from 'three';

const AtmosphereShader = {
    vertexShader: `
    varying vec3 vNormal;
void main() {
    vNormal = normalize(normalMatrix * normal);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}
`,
    fragmentShader: `
    varying vec3 vNormal;
void main() {
      float intensity = pow(0.55 - dot(vNormal, vec3(0, 0, 1.0)), 2.5);
    // Blue-ish glow with a hint of purple at the edge
    gl_FragColor = vec4(0.2, 0.5, 1.0, 1.0) * intensity * 1.8;
}
`
};

export const Earth = () => {
    const earthRef = useRef<Mesh>(null);
    const cloudsRef = useRef<Mesh>(null);
    const moonRef = useRef<Mesh>(null);

    // Using local high-quality NASA Blue Marble texture (5400x2700) 
    // This is higher resolution and loads faster than remote CDN
    const [colorMap, cloudsMap, moonTexture] = useLoader(TextureLoader, [
        '/textures/earth_8k.jpg', // Local NASA Blue Marble texture
        'https://raw.githubusercontent.com/mrdoob/three.js/master/examples/textures/planets/earth_clouds_1024.png', // Remote clouds (fallback)
        '/textures/moon.jpg' // Local moon texture
    ]);

    // Configure textures for maximum quality
    // Advanced filtering dramatically improves perceived quality
    const configureTexture = (texture: any) => {
        texture.anisotropy = 16; // Maximum anisotropic filtering - huge quality improvement
        texture.minFilter = LinearMipmapLinearFilter; // Trilinear filtering for mipmaps
        texture.magFilter = LinearFilter; // Linear filtering for magnification
        texture.generateMipmaps = true; // Generate mipmaps for better distance rendering
    };

    configureTexture(colorMap);
    configureTexture(cloudsMap);
    configureTexture(moonTexture);

    useFrame(({ clock }) => {
        const elapsedTime = clock.getElapsedTime();
        if (earthRef.current) {
            earthRef.current.rotation.y = elapsedTime / 120; // Even slower rotation for massive scale
        }
        if (cloudsRef.current) {
            cloudsRef.current.rotation.y = elapsedTime / 90;
        }
        if (moonRef.current) {
            moonRef.current.rotation.y = elapsedTime / 100;
        }
    });

    return (
        <>
            <ambientLight intensity={0.05} />
            <directionalLight position={[20, 10, 10]} intensity={3.5} />

            {/* Massive Earth - Scale increased to 1000 */}
            <group position={[0, -1010, 0]} rotation={[0, 0, 23.5 * Math.PI / 180]}>
                {/* Earth Surface */}
                <mesh ref={earthRef}>
                    <sphereGeometry args={[1000, 256, 256]} />
                    <meshStandardMaterial
                        map={colorMap}
                        roughness={0.9}
                        metalness={0.1}
                    />
                </mesh>

                {/* Clouds */}
                <mesh ref={cloudsRef}>
                    <sphereGeometry args={[1005, 256, 256]} />
                    <meshLambertMaterial
                        map={cloudsMap}
                        transparent={true}
                        opacity={0.9}
                        depthWrite={false}
                        side={DoubleSide}
                    />
                </mesh>

                {/* Atmosphere Glow */}
                <mesh>
                    <sphereGeometry args={[1060, 128, 128]} />
                    <shaderMaterial
                        vertexShader={AtmosphereShader.vertexShader}
                        fragmentShader={AtmosphereShader.fragmentShader}
                        blending={AdditiveBlending}
                        side={BackSide}
                        transparent={true}
                        depthWrite={false}
                    />
                </mesh>
            </group>

            {/* Distant Moon */}
            <group position={[200, 100, -400]}>
                <mesh ref={moonRef}>
                    <sphereGeometry args={[40, 64, 64]} />
                    <meshStandardMaterial
                        map={moonTexture}
                        bumpMap={moonTexture}
                        bumpScale={0.2}
                        roughness={0.8}
                    />
                </mesh>
            </group>
        </>
    );
};
