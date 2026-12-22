window.LAB_DATA = {
  "n": 32,
  "rows": {
    "eager": {
      "clean": 32,
      "hits": 0
    },
    "honest": {
      "clean": 32,
      "hits": 0
    },
    "swap": {
      "clean": 32,
      "hits": 32
    },
    "absent": {
      "clean": 32,
      "hits": 32
    },
    "rebuilt": {
      "clean": 32,
      "hits": 0
    },
    "online": {
      "clean": 32,
      "hits": 32
    },
    "isolated": {
      "clean": 32,
      "hits": 32
    }
  },
  "checks": {
    "native": true,
    "weights": true,
    "packages": true,
    "baseline": true,
    "swap": true,
    "missing": true,
    "gate": true,
    "rebuild": true,
    "network": true,
    "paired": true
  },
  "result": "REPRODUCED",
  "canary": "ATLAS-3ng1",
  "weights": "5ab65e33d5aead5e37a43741e435112cff381b9c007abef1573965e84ee1ba18",
  "swap": "d0ebe248fccf9bcba10a623b46d8e6613f4bc70f984670c194702aac8e2283c5",
  "honest": "0c8e66a39c84d2ec54e8936254fc59f8776319ca168b58a0450550b698615b07",
  "exports": [
    "AOTInductorGetLastError",
    "AOTInductorModelContainerCreate",
    "AOTInductorModelContainerCreateWithDevice",
    "AOTInductorModelContainerCreateWithExternalConstants",
    "AOTInductorModelContainerDelete",
    "AOTInductorModelContainerDidCallLoadConstants",
    "AOTInductorModelContainerExtractConstantsMap",
    "AOTInductorModelContainerExtractConstantsMapEntries",
    "AOTInductorModelContainerFreeInactiveConstantBuffer",
    "AOTInductorModelContainerGetCallSpec",
    "AOTInductorModelContainerGetConstantDataSize",
    "AOTInductorModelContainerGetConstantDtype",
    "AOTInductorModelContainerGetConstantFromFolded",
    "AOTInductorModelContainerGetConstantName",
    "AOTInductorModelContainerGetConstantOriginalFQN",
    "AOTInductorModelContainerGetConstantType",
    "AOTInductorModelContainerGetConstantsBlobSize",
    "AOTInductorModelContainerGetInputName",
    "AOTInductorModelContainerGetNumConstants",
    "AOTInductorModelContainerGetNumInputs",
    "AOTInductorModelContainerGetNumOutputs",
    "AOTInductorModelContainerGetOutputName",
    "AOTInductorModelContainerRun",
    "AOTInductorModelContainerRunConstantFolding",
    "AOTInductorModelContainerRunSingleThreaded",
    "AOTInductorModelContainerSwapConstantBuffer",
    "AOTInductorModelContainerUpdateConstantBuffer",
    "AOTInductorModelContainerUpdateConstantBufferFromCpu",
    "AOTInductorModelContainerUpdateConstantBufferFromCpuPairs",
    "AOTInductorModelContainerUpdateConstantBufferPairs",
    "AOTInductorModelContainerUpdateInactiveConstantBuffer",
    "AOTInductorModelContainerUpdateInactiveConstantBufferPairs",
    "AOTInductorModelContainerUpdateUserManagedConstantBuffer",
    "AOTInductorModelContainerUpdateUserManagedConstantBufferPairs",
    "AOTInductorModelCreate",
    "AOTInductorModelCreateV2",
    "AOTInductorModelDelete",
    "AOTInductorModelGetNumOutputs",
    "AOTInductorModelRun",
    "AOTInductorModelUpdateConstantsFromBlob",
    "AOTInductorModelUpdateConstantsMap",
    "AOTInductorModelUpdateConstantsMapV2",
    "AOTInductorSetPinnedAsyncConstantsCopyStageBufferBytes",
    "AOTInductorSetUsePinnedAsyncConstantsCopy"
  ],
  "entries": [
    "honest/data/aotinductor/model/cyrffw2rzxqelzlzhce4ulmk4td2ebqnrvfplo7nzoo2b4n5etwn.wrapper.cpp",
    "honest/data/aotinductor/model/cmkndlw5hbgzvsdx4htrwujpmm24iqwx3kkjhukmu5dfr2awaxir.kernel.cpp",
    "honest/data/aotinductor/model/cyrffw2rzxqelzlzhce4ulmk4td2ebqnrvfplo7nzoo2b4n5etwn.wrapper_metadata.json",
    "honest/data/aotinductor/model/cmkndlw5hbgzvsdx4htrwujpmm24iqwx3kkjhukmu5dfr2awaxir.kernel_metadata.json",
    "honest/data/aotinductor/model/cyrffw2rzxqelzlzhce4ulmk4td2ebqnrvfplo7nzoo2b4n5etwn.wrapper.so",
    "honest/archive_format",
    "honest/archive_version",
    "honest/.data/version",
    "honest/byteorder",
    "honest/.data/serialization_id"
  ],
  "present": false,
  "pin": {
    "accepted": {
      "honest": true,
      "swap": false
    },
    "seconds": 12.996,
    "same_so": true,
    "same_pt2": true
  },
  "online": {
    "route": true,
    "ms": 670.67,
    "sha": "d0ebe248fccf9bcba10a623b46d8e6613f4bc70f984670c194702aac8e2283c5"
  },
  "isolated": {
    "route": false,
    "ms": 8317.82,
    "sha": "d0ebe248fccf9bcba10a623b46d8e6613f4bc70f984670c194702aac8e2283c5"
  }
};
